#!/usr/bin/env python3
"""
Tote Fine Alignment Node
=========================
QR/마커 기반 토트 미세 정렬.

Nav2로 토트 앞 waypoint 도착 후:
  1. 정면 카메라 ON (ROS2 Bool 토픽)
  2. QR/마커 검출 → 화면 중앙에서 가장 가까운 것 선택
  3. pixel error → cmd_vel로 미세 이동 (Nav2 안 거침)
  4. 수렴 → 카메라 OFF → 완료 응답

Interface:
  Service:   /{ns}/tote_align        (std_srvs/Trigger)
  Subscribe: /{ns}/front_camera/compressed
  Publish:   /{ns}/cmd_vel
  Publish:   /{ns}/front_camera/enable  (std_msgs/Bool)
"""

import rclpy
from rclpy.node import Node
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.executors import MultiThreadedExecutor

from sensor_msgs.msg import CompressedImage
from geometry_msgs.msg import Twist
from std_msgs.msg import Bool, String
from std_srvs.srv import Trigger

import numpy as np
import cv2
import time
import math
import json


class ToteAlignNode(Node):

    def __init__(self):
        super().__init__('tote_align')

        # ── Parameters ──
        self.declare_parameter('robot_namespace', 'robot_01')
        self.declare_parameter('kp', 0.002)            # pixel → m/s 변환 게인
        self.declare_parameter('max_speed', 0.12)       # 미세 이동 최대 속도 (m/s)
        self.declare_parameter('pixel_threshold', 25)    # 수렴 판정 (px) — 15→25 완화
        self.declare_parameter('timeout_sec', 20.0)     # 정렬 타임아웃 — 10→20초
        self.declare_parameter('settle_count', 2)       # N프레임 연속 수렴 시 완료 — 3→2
        self.declare_parameter('target_offset_px', 140)   # slide 오프셋 보정 (양수=오른쪽)
        self.declare_parameter('miss_tolerance', 3)      # 마커 미감지 허용 연속 프레임 수
        self.declare_parameter('ema_alpha', 0.4)        # 마커 위치 EMA 필터 계수 (0~1, 작을수록 안정)
        # ── Phase 1: Unity 오프셋 기반 이동 파라미터 ──
        self.declare_parameter('align_speed', 0.4)         # 오프셋 이동 속도 (m/s)
        self.declare_parameter('offset_query_timeout', 3.0) # Unity 오프셋 쿼리 타임아웃 (초)
        self.declare_parameter('offset_sign', -1.0)        # 오프셋→cmd_vel 부호 보정 (로봇 방향에 따라 ±1)
        # ── Fallback: 하드코딩 이동 파라미터 ──
        self.declare_parameter('hardcoded_speed', -0.4)    # linear.y (m/s), 음수=왼쪽
        self.declare_parameter('hardcoded_duration', 1.7)  # 이동 시간 (초)

        self.ns = self.get_parameter('robot_namespace').value
        self.kp = self.get_parameter('kp').value
        self.max_speed = self.get_parameter('max_speed').value
        self.pixel_threshold = self.get_parameter('pixel_threshold').value
        self.timeout = self.get_parameter('timeout_sec').value
        self.settle_target = self.get_parameter('settle_count').value
        self.target_offset_px = self.get_parameter('target_offset_px').value
        self.miss_tolerance = self.get_parameter('miss_tolerance').value
        self.ema_alpha = self.get_parameter('ema_alpha').value
        self.align_speed = self.get_parameter('align_speed').value
        self.offset_query_timeout = self.get_parameter('offset_query_timeout').value
        self.offset_sign = self.get_parameter('offset_sign').value
        self.hardcoded_speed = self.get_parameter('hardcoded_speed').value
        self.hardcoded_duration = self.get_parameter('hardcoded_duration').value

        # ── State ──
        self.latest_image = None
        self.aligning = False
        self._tote_offset_data = None

        self.cb_group = ReentrantCallbackGroup()

        # ── Subscribe: 정면 카메라 이미지 ──
        self.image_sub = self.create_subscription(
            CompressedImage,
            f'/{self.ns}/front_camera/compressed',
            self._on_image, 10,
            callback_group=self.cb_group)

        # ── Publish: cmd_vel (미세 이동) ──
        self.cmd_vel_pub = self.create_publisher(
            Twist, f'/{self.ns}/cmd_vel', 10)

        # ── Publish: 카메라 ON/OFF ──
        self.cam_enable_pub = self.create_publisher(
            Bool, f'/{self.ns}/front_camera/enable', 10)

        # ── Publish/Subscribe: Unity 오프셋 쿼리 ──
        self.offset_query_pub = self.create_publisher(
            String, f'/{self.ns}/tote_offset_query', 10)
        self.offset_sub = self.create_subscription(
            String, f'/{self.ns}/tote_offset',
            self._on_tote_offset, 10,
            callback_group=self.cb_group)

        # ── Service: bridge에서 호출하는 정렬 트리거 ──
        self.align_srv = self.create_service(
            Trigger, f'/{self.ns}/tote_align',
            self._handle_align,
            callback_group=self.cb_group)

        self.get_logger().info(
            f'[ToteAlign] Ready  ns={self.ns}  '
            f'kp={self.kp}  threshold={self.pixel_threshold}px  '
            f'max_speed={self.max_speed}m/s')

    # =================================================================
    #  Callbacks
    # =================================================================

    def _on_image(self, msg):
        arr = np.frombuffer(msg.data, np.uint8)
        img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if img is not None:
            self.latest_image = img

    def _on_tote_offset(self, msg):
        try:
            self._tote_offset_data = json.loads(msg.data)
        except json.JSONDecodeError:
            self.get_logger().warn(f'[ToteAlign] Invalid offset JSON: {msg.data}')

    def _query_tote_offset(self):
        """Unity에 토트 오프셋 쿼리 → 응답 대기 → offset(m) 반환 or None"""
        self._tote_offset_data = None
        query_msg = String(data='query')
        self.offset_query_pub.publish(query_msg)

        t0 = time.time()
        while time.time() - t0 < self.offset_query_timeout:
            if self._tote_offset_data is not None:
                data = self._tote_offset_data
                if data.get('found', False):
                    offset = data['offset']
                    tote_name = data.get('tote', '?')
                    self.get_logger().info(
                        f'[ToteAlign] Unity offset: {offset:.4f}m (tote={tote_name})')
                    return offset
                else:
                    self.get_logger().warn('[ToteAlign] Unity: no tote found')
                    return None
            time.sleep(0.05)

        self.get_logger().warn(
            f'[ToteAlign] Offset query timeout ({self.offset_query_timeout}s)')
        return None

    # =================================================================
    #  Camera control (Unity 쪽 Bool 토픽)
    # =================================================================

    def _set_camera(self, on: bool):
        msg = Bool(data=on)

        # 디버그: 토픽 연결 상태 확인
        enable_topic = f'/{self.ns}/front_camera/enable'
        image_topic = f'/{self.ns}/front_camera/compressed'
        enable_subs = self.cam_enable_pub.get_subscription_count()
        # topic info로 publisher 수 확인
        topic_list = self.get_topic_names_and_types()
        image_found = any(t[0] == image_topic for t in topic_list)
        self.get_logger().info(
            f'[DEBUG] enable topic [{enable_topic}] subs={enable_subs}  '
            f'image topic exists={image_found}')

        for _ in range(5):
            self.cam_enable_pub.publish(msg)
            time.sleep(0.1)
        self.get_logger().info(f'Front camera {"ON" if on else "OFF"} (published 5x)')

    # =================================================================
    #  Marker Detection
    #  토트 마커 = QR 텍스처 패치 (실제 QR 아님)
    #  전략: 주변 토트 대비 채도가 떨어지는 영역 = 마커
    #        (토트 = 유채색 단색, 마커 = 회색 텍스처)
    #        → 색상 무관 (보라/빨강/파랑 등 어떤 토트든 동작)
    # =================================================================

    def _detect_markers(self, image):
        """마커 중앙점 리스트 반환: [(cx, cy), ...]"""
        h, w = image.shape[:2]
        hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
        sat = hsv[:, :, 1].astype(np.float32)

        # ── Step 1: 로컬 채도 대비 ──
        # 주변 평균 채도 vs 실제 채도 → 차이가 큰 곳 = 마커
        # (토트 표면은 채도 균일, 마커 패치만 채도 낮음)
        sat_local = cv2.GaussianBlur(sat, (61, 61), 0)
        sat_drop = sat_local - sat       # 양수 = 주변보다 채도 낮음

        # ── Step 2: 채도 드롭 마스크 ──
        drop_thresh = 15
        drop_mask = (sat_drop > drop_thresh).astype(np.uint8) * 255

        # 배경/선반 제외: 원래 채도가 낮은 곳은 무시
        # (토트 근처에서만 채도 드롭이 의미 있음)
        tote_area = (sat > 40).astype(np.uint8) * 255
        k_dilate = cv2.getStructuringElement(cv2.MORPH_RECT, (21, 21))
        near_tote = cv2.dilate(tote_area, k_dilate, iterations=1)
        drop_mask = cv2.bitwise_and(drop_mask, near_tote)

        # ── Step 3: 모폴로지 → 패치를 하나의 blob으로 ──
        k_close = cv2.getStructuringElement(cv2.MORPH_RECT, (11, 11))
        drop_mask = cv2.morphologyEx(drop_mask, cv2.MORPH_CLOSE, k_close)
        k_open = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
        drop_mask = cv2.morphologyEx(drop_mask, cv2.MORPH_OPEN, k_open)

        # ── Step 4: contour → 네모 필터링 ──
        contours, _ = cv2.findContours(
            drop_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        img_area = h * w
        centers = []

        for cnt in contours:
            area = cv2.contourArea(cnt)
            if area < img_area * 0.001 or area > img_area * 0.08:
                continue

            x, y, bw, bh = cv2.boundingRect(cnt)
            aspect = bw / bh if bh > 0 else 0
            if not (0.4 < aspect < 2.5):
                continue

            cx = x + bw / 2.0
            cy = y + bh / 2.0
            centers.append((cx, cy))

            # 해당 영역의 채도 드롭 평균
            roi_drop = sat_drop[y:y+bh, x:x+bw]
            avg_drop = float(np.mean(roi_drop))
            self.get_logger().info(
                f'  marker: ({cx:.0f},{cy:.0f}) '
                f'{bw}x{bh} aspect={aspect:.1f} sat_drop={avg_drop:.0f}')

        # ── 디버그 이미지 저장 ──
        # 채도 드롭 맵을 시각화 (밝을수록 드롭 큼)
        sat_drop_viz = np.clip(sat_drop * 3, 0, 255).astype(np.uint8)
        self._save_debug(image, sat_drop_viz, drop_mask, centers, w, h)

        return centers

    def _save_debug(self, image, mid_mask, final_mask, centers, w, h):
        """디버그: 원본(마커+타겟) | 중간결과 | 최종마스크"""
        debug = image.copy()
        tx = int(w / 2.0 + self.target_offset_px)
        ty = h // 2
        for (cx, cy) in centers:
            cv2.circle(debug, (int(cx), int(cy)), 12, (0, 0, 255), 3)
        cv2.line(debug, (tx-25, ty), (tx+25, ty), (0, 255, 0), 2)
        cv2.line(debug, (tx, ty-25), (tx, ty+25), (0, 255, 0), 2)
        cv2.circle(debug, (w//2, h//2), 5, (255, 0, 0), -1)
        cv2.putText(debug, f'{len(centers)} markers (offset={self.target_offset_px}px)',
                    (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)

        mid_bgr = cv2.cvtColor(mid_mask, cv2.COLOR_GRAY2BGR)
        final_bgr = cv2.cvtColor(final_mask, cv2.COLOR_GRAY2BGR)
        combined = np.hstack([debug, mid_bgr, final_bgr])

        # 원본 이미지도 따로 저장 (픽셀값 확인용)
        cv2.imwrite('/tmp/tote_align_raw.jpg', image)

        path = '/tmp/tote_align_debug.jpg'
        cv2.imwrite(path, combined)
        self.get_logger().info(f'Debug: {path}')

    def _nearest_to_center(self, centers, img_w, img_h):
        """화면 중앙에서 가장 가까운 마커 반환"""
        cx_img = img_w / 2.0
        cy_img = img_h / 2.0
        best, best_d = None, float('inf')
        for pt in centers:
            d = math.hypot(pt[0] - cx_img, pt[1] - cy_img)
            if d < best_d:
                best_d = d
                best = pt
        return best

    def _nearest_to_point(self, centers, prev_pt):
        """이전 타겟 위치에서 가장 가까운 마커 반환 (추적)"""
        best, best_d = None, float('inf')
        for pt in centers:
            d = math.hypot(pt[0] - prev_pt[0], pt[1] - prev_pt[1])
            if d < best_d:
                best_d = d
                best = pt
        return best

    # =================================================================
    #  Service handler
    # =================================================================

    def _handle_align(self, request, response):
        if self.aligning:
            response.success = False
            response.message = 'Already aligning'
            return response

        self.aligning = True
        try:
            ok, msg = self._run_alignment()
            response.success = ok
            response.message = msg
        except Exception as e:
            response.success = False
            response.message = str(e)
            self.get_logger().error(f'Align error: {e}')
        finally:
            self.cmd_vel_pub.publish(Twist())   # 정지
            # self._set_camera(False)           # 기본 ON 모드에서는 스킵
            self.aligning = False

        return response

    # =================================================================
    #  Alignment loop
    # =================================================================

    def _run_alignment(self):
        # ── Phase 1: Unity 오프셋 기반 이동 ──
        offset = self._query_tote_offset()

        if offset is not None:
            # 오프셋 기반 이동: offset(m) → 이동 시간 계산
            distance = abs(offset)
            if distance < 0.01:
                self.get_logger().info('[ToteAlign] 오프셋 < 1cm, 이동 불필요')
                return True, f'Already aligned (offset={offset:.4f}m)'

            duration = distance / self.align_speed
            direction = self.offset_sign * (1.0 if offset > 0 else -1.0)
            vel = direction * self.align_speed

            self.get_logger().info(
                f'[ToteAlign] 오프셋 이동: offset={offset:.4f}m '
                f'vel={vel:.3f}m/s duration={duration:.2f}s')

            twist = Twist()
            twist.linear.y = vel
            t0 = time.time()
            while time.time() - t0 < duration:
                self.cmd_vel_pub.publish(twist)
                time.sleep(0.05)

            self.cmd_vel_pub.publish(Twist())
            self.get_logger().info('[ToteAlign] 오프셋 이동 완료')
            return True, f'Offset aligned ({offset:.4f}m)'

        # ── Fallback: 하드코딩 이동 ──
        self.get_logger().warn('[ToteAlign] 오프셋 쿼리 실패 → 하드코딩 fallback')
        twist = Twist()
        twist.linear.y = self.hardcoded_speed
        t0 = time.time()
        while time.time() - t0 < self.hardcoded_duration:
            self.cmd_vel_pub.publish(twist)
            time.sleep(0.05)

        self.cmd_vel_pub.publish(Twist())
        self.get_logger().info('[ToteAlign] 하드코딩 이동 완료')
        return True, 'Hardcoded fallback done'

        # ── Phase 2: 카메라 기반 미세 정렬 (선택적) ──
        # ok, msg = self._run_camera_alignment()
        # if ok:
        #     return True, f'Camera aligned: {msg}'
        # self.get_logger().warn(f'[ToteAlign] 카메라 정렬 실패 ({msg}), Phase1 이동만으로 진행')
        # return True, f'Hardcoded move done (camera failed: {msg})'

    def _run_camera_alignment(self):
        """카메라 기반 마커 정렬 (Phase 2)"""
        # 1. 첫 프레임 대기 (카메라는 Unity에서 기본 ON)
        self.latest_image = None
        # self._set_camera(True)  # 기본 ON이므로 스킵

        t0 = time.time()
        while self.latest_image is None:
            elapsed = time.time() - t0
            if elapsed > 15.0:
                enable_subs = self.cam_enable_pub.get_subscription_count()
                return False, (
                    f'No image from front_camera (timeout 15s). '
                    f'enable_subs={enable_subs}')
            # 구독자가 붙을 때까지 enable 메시지 반복 발행
            self.cam_enable_pub.publish(Bool(data=True))
            if int(elapsed) % 2 == 0 and elapsed - int(elapsed) < 0.15:
                enable_subs = self.cam_enable_pub.get_subscription_count()
                self.get_logger().info(
                    f'[DEBUG] Waiting for image... {elapsed:.1f}s  '
                    f'enable_subs={enable_subs}')
            time.sleep(0.1)

        self.get_logger().info('Image received — alignment loop start')

        # 2. 서보 루프
        settle = 0
        miss_count = 0         # 연속 미감지 카운터
        locked_target = None   # 첫 프레임에서 잡은 타겟 위치 (이후 추적용)
        ema_x = None           # EMA 필터된 마커 x 좌표
        t_start = time.time()

        while time.time() - t_start < self.timeout:
            if self.latest_image is None:
                time.sleep(0.05)
                continue

            image = self.latest_image
            self.latest_image = None      # consume
            h, w = image.shape[:2]

            # 마커 검출
            centers = self._detect_markers(image)

            if not centers:
                miss_count += 1
                # miss_tolerance 이내면 settle 유지, 이전 속도도 유지
                if miss_count <= self.miss_tolerance:
                    self.get_logger().warn(
                        f'No markers detected ({miss_count}/{self.miss_tolerance} miss, '
                        f'settle={settle}, elapsed={time.time()-t_start:.1f}s)')
                else:
                    # 허용 초과 → settle 리셋, 정지
                    self.cmd_vel_pub.publish(Twist())
                    settle = 0
                    self.get_logger().warn(
                        f'No markers detected (miss>{self.miss_tolerance}, '
                        f'settle reset, elapsed={time.time()-t_start:.1f}s)')
                time.sleep(0.1)
                continue

            miss_count = 0  # 감지 성공 → 미감지 카운터 리셋

            # 첫 프레임: 화면 중앙 nearest → 타겟 락온
            # 이후: 이전 타겟 위치에 가장 가까운 마커 추적
            if locked_target is None:
                target = self._nearest_to_center(centers, w, h)
                locked_target = target
                self.get_logger().info(
                    f'Target locked at ({target[0]:.0f}, {target[1]:.0f})')
            else:
                target = self._nearest_to_point(centers, locked_target)
                locked_target = target   # 추적 위치 갱신
            if target is None:
                continue

            # EMA 필터: 마커 위치 안정화 (44~117px 변동 → 수렴 가능하게)
            raw_x = target[0]
            if ema_x is None:
                ema_x = raw_x
            else:
                ema_x = self.ema_alpha * raw_x + (1.0 - self.ema_alpha) * ema_x

            # slide 오프셋 반영: 타겟 = 이미지 중앙 + offset
            target_x = w / 2.0 + self.target_offset_px
            error_x = ema_x - target_x

            self.get_logger().info(
                f'error_x={error_x:+.1f}px (raw={raw_x:.0f} ema={ema_x:.0f})  '
                f'({len(centers)} markers, settle={settle})')

            # 수렴 판정
            if abs(error_x) < self.pixel_threshold:
                settle += 1
                self.cmd_vel_pub.publish(Twist())
                if settle >= self.settle_target:
                    self.get_logger().info(
                        f'=== Aligned! final error={error_x:.1f}px ===')
                    return True, f'Aligned (error={error_x:.1f}px)'
                time.sleep(0.05)
                continue

            settle = 0

            # cmd_vel 계산
            #   error_x > 0 : 마커가 화면 오른쪽 → 로봇이 오른쪽으로 이동
            #   platform 180° 회전 → linear.y 방향 반전
            #   ∴ vel_y = +error_x * kp
            vel_y = error_x * self.kp
            vel_y = max(-self.max_speed, min(self.max_speed, vel_y))

            twist = Twist()
            twist.linear.y = vel_y
            self.cmd_vel_pub.publish(twist)
            time.sleep(0.05)

        # 타임아웃
        self.cmd_vel_pub.publish(Twist())
        return False, f'Alignment timeout ({self.timeout}s)'


# =====================================================================
#  main
# =====================================================================

def main():
    import sys
    rclpy.init(args=sys.argv)
    node = ToteAlignNode()
    executor = MultiThreadedExecutor(num_threads=4)
    executor.add_node(node)
    try:
        executor.spin()
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
