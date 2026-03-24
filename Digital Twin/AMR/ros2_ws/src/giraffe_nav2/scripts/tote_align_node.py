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
from std_msgs.msg import Bool
from std_srvs.srv import Trigger

import numpy as np
import cv2
import time
import math


class ToteAlignNode(Node):

    def __init__(self):
        super().__init__('tote_align')

        # ── Parameters ──
        self.declare_parameter('robot_namespace', 'robot_01')
        self.declare_parameter('kp', 0.002)            # pixel → m/s 변환 게인
        self.declare_parameter('max_speed', 0.08)       # 미세 이동 최대 속도 (m/s)
        self.declare_parameter('pixel_threshold', 15)   # 수렴 판정 (px)
        self.declare_parameter('timeout_sec', 10.0)     # 정렬 타임아웃
        self.declare_parameter('settle_count', 3)       # N프레임 연속 수렴 시 완료

        self.ns = self.get_parameter('robot_namespace').value
        self.kp = self.get_parameter('kp').value
        self.max_speed = self.get_parameter('max_speed').value
        self.pixel_threshold = self.get_parameter('pixel_threshold').value
        self.timeout = self.get_parameter('timeout_sec').value
        self.settle_target = self.get_parameter('settle_count').value

        # ── State ──
        self.latest_image = None
        self.aligning = False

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

    # =================================================================
    #  Camera control (Unity 쪽 Bool 토픽)
    # =================================================================

    def _set_camera(self, on: bool):
        msg = Bool(data=on)
        for _ in range(3):
            self.cam_enable_pub.publish(msg)
            time.sleep(0.05)
        self.get_logger().info(f'Front camera {"ON" if on else "OFF"}')

    # =================================================================
    #  Marker Detection
    #  토트의 마커 = QR 텍스처가 붙은 네모 (실제 QR 아님)
    #  전략: 고대비 텍스처 영역(variance 높은 사각형)을 찾는다
    # =================================================================

    def _detect_markers(self, image):
        """마커 중앙점 리스트 반환: [(cx, cy), ...]"""
        centers = []
        h, w = image.shape[:2]
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

        # ── 방법 1: Canny 엣지 → 사각형 contour ──
        blurred = cv2.GaussianBlur(gray, (5, 5), 0)
        edges = cv2.Canny(blurred, 30, 100)

        # 엣지를 약간 팽창시켜 끊긴 선을 연결
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
        edges = cv2.dilate(edges, kernel, iterations=1)

        contours, _ = cv2.findContours(
            edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        img_area = h * w
        candidates = []

        for cnt in contours:
            area = cv2.contourArea(cnt)
            # 이미지 대비 0.5% ~ 20%
            if area < img_area * 0.005 or area > img_area * 0.20:
                continue

            peri = cv2.arcLength(cnt, True)
            approx = cv2.approxPolyDP(cnt, 0.05 * peri, True)

            # 4~6 꼭짓점 허용 (약간 울퉁불퉁해도 OK)
            if 4 <= len(approx) <= 6:
                x, y, bw, bh = cv2.boundingRect(approx)
                aspect = bw / bh if bh > 0 else 0
                if 0.5 < aspect < 2.0:
                    # 내부 텍스처 확인: 마커 영역은 variance가 높음
                    roi = gray[y:y+bh, x:x+bw]
                    if roi.size > 0:
                        variance = float(np.var(roi))
                        candidates.append((x + bw/2.0, y + bh/2.0,
                                           area, variance, (x, y, bw, bh)))

        # ── 방법 2: 텍스처 기반 (variance 높은 영역 직접 탐색) ──
        if not candidates:
            # 슬라이딩 윈도우로 고대비 영역 탐색
            step = 40
            win = 60
            for sy in range(0, h - win, step):
                for sx in range(0, w - win, step):
                    roi = gray[sy:sy+win, sx:sx+win]
                    variance = float(np.var(roi))
                    if variance > 1500:  # 고대비 텍스처
                        candidates.append((sx + win/2.0, sy + win/2.0,
                                           win*win, variance, (sx, sy, win, win)))

        # variance 높은 순으로 정렬 → 상위만 사용
        candidates.sort(key=lambda c: c[3], reverse=True)

        # 너무 가까운 중복 제거 (같은 마커를 여러 번 잡는 것 방지)
        used = []
        for (cx, cy, area, var, bbox) in candidates:
            too_close = False
            for (ux, uy) in used:
                if math.hypot(cx - ux, cy - uy) < 30:
                    too_close = True
                    break
            if not too_close:
                centers.append((cx, cy))
                used.append((cx, cy))
                self.get_logger().info(
                    f'  marker: center=({cx:.0f},{cy:.0f}) '
                    f'area={area:.0f} variance={var:.0f} '
                    f'bbox={bbox}')

        # ── 디버그 이미지 저장 (첫 프레임만) ──
        if not hasattr(self, '_debug_saved'):
            self._debug_saved = True
            debug = image.copy()
            # 검출된 마커에 빨간 원
            for (cx, cy) in centers:
                cv2.circle(debug, (int(cx), int(cy)), 10, (0, 0, 255), 2)
            # 화면 중앙에 초록 십자
            cv2.line(debug, (w//2-20, h//2), (w//2+20, h//2), (0,255,0), 2)
            cv2.line(debug, (w//2, h//2-20), (w//2, h//2+20), (0,255,0), 2)
            path = '/tmp/tote_align_debug.jpg'
            cv2.imwrite(path, debug)
            self.get_logger().info(f'Debug image saved: {path}')

        return centers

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
            self._set_camera(False)             # 카메라 OFF
            self.aligning = False

        return response

    # =================================================================
    #  Alignment loop
    # =================================================================

    def _run_alignment(self):
        # 1. 카메라 ON + 첫 프레임 대기
        self.latest_image = None
        self._set_camera(True)

        t0 = time.time()
        while self.latest_image is None:
            if time.time() - t0 > 10.0:
                return False, 'No image from front_camera (timeout 10s)'
            time.sleep(0.1)

        self.get_logger().info('Image received — alignment loop start')

        # 2. 서보 루프
        settle = 0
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
                self.cmd_vel_pub.publish(Twist())
                settle = 0
                self.get_logger().warn(
                    f'No markers detected (frame {h}x{w}, '
                    f'elapsed={time.time()-t_start:.1f}s)')
                time.sleep(0.1)
                continue

            # 화면 중앙 nearest
            target = self._nearest_to_center(centers, w, h)
            if target is None:
                continue

            error_x = target[0] - w / 2.0

            self.get_logger().info(
                f'error_x={error_x:+.1f}px  '
                f'({len(centers)} markers detected)')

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
            #   ROS cmd_vel.linear.y > 0 : 왼쪽 이동
            #   ∴ vel_y = -error_x * kp
            vel_y = -error_x * self.kp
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

def main(args=None):
    rclpy.init(args=args)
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
