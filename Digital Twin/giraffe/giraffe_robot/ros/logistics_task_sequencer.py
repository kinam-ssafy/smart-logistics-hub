#!/usr/bin/env python3
"""
LogisticsTaskSequencer v2 — Camera + SCARA IK 통합
====================================================
FMS 미션 노드에서 ACTION_PICKUP/ACTION_DROPOFF 액션 수행 시
로봇 팔 관절을 순차 제어하여 Pick & Place를 실행.

v2 추가 사항:
  - SCARA 2D IK (C# → Python 포팅)
  - 카메라 기반 물체 감지 (OpenCV)
  - 적응형 그리퍼 각도 (물체 폭 기반)
  - 카메라 ROS2 ON/OFF 제어

모드:
  use_vla=True              → VLA 추론 (기존)
  use_camera=True           → 카메라 + IK 가이드 (신규)
  use_camera=False          → Rule-based fallback (기존)

관절 구조 (시퀀서용 11-DOF):
  [0] slot_carriage    (prismatic, m)   — 수직 슬롯 이동
  [1] arm_carriage     (prismatic, m)   — 팔 수직 이동
  [2] arm_yaw          (revolute, rad)  — 팔 요 회전
  [3] arm_elbow        (revolute, rad)  — 팔 엘보
  [4] wrist_roll       (revolute, rad)  — 손목 롤
  [5] gripper_right    (revolute, rad)  — 그리퍼 우
  [6] gripper_left     (revolute, rad)  — 그리퍼 좌
  [7] gripper_right2   (revolute, rad)  — 그리퍼 우2
  [8] gripper_left2    (revolute, rad)  — 그리퍼 좌2
  [9] tote_slide_left  (prismatic, m)   — 토트 슬라이드 좌
  [10] tote_slide_right (prismatic, m)  — 토트 슬라이드 우

토트 파지/해제: /robot_01/tote_grip (String) — "grip" / "release" / "return"

사용법:
  source /opt/ros/humble/setup.bash
  python3 logistics_task_sequencer.py
  # 별도 터미널:
  ros2 topic pub --once /task_command std_msgs/String "data: 'pickup:tier=0'"
"""

import rclpy
from rclpy.node import Node
from rclpy.callback_groups import ReentrantCallbackGroup
from sensor_msgs.msg import JointState, CompressedImage
from std_msgs.msg import String, Bool
from std_srvs.srv import Trigger
import numpy as np
import math
import time
import threading
from enum import Enum, auto

try:
    import cv2
    HAS_CV2 = True
except ImportError:
    HAS_CV2 = False
    print("[WARN] OpenCV not found. Camera detection disabled. pip install opencv-python")


# =====================================================================
# Constants
# =====================================================================

SEQ_JOINT_NAMES = [
    'slot_carriage', 'arm_carriage', 'arm_yaw', 'arm_elbow',
    'wrist_roll', 'gripper_right', 'gripper_left',
    'gripper_right2', 'gripper_left2',
    'tote_slide_left', 'tote_slide_right',
    'scanner_yaw', 'scanner_arm2',           # Scanner 관절 추가
]
NUM_JOINTS = len(SEQ_JOINT_NAMES)  # 13

# 관절 인덱스
SLOT_CARRIAGE = 0
ARM_CARRIAGE = 1
ARM_YAW = 2
ARM_ELBOW = 3
WRIST_ROLL = 4
GRIPPER_R = 5
GRIPPER_L = 6
GRIPPER_R2 = 7
GRIPPER_L2 = 8
TOTE_SLIDE_L = 9
TOTE_SLIDE_R = 10
SCANNER_YAW = 11
SCANNER_ARM2 = 12

HOME_POSITION = [0.0] * NUM_JOINTS

# 관절별 보간 속도 (C# LogisticsTaskSequencer와 동일)
# prismatic: m/s,  revolute: rad/s
JOINT_SPEEDS = [
    1.1,                    # slot_carriage   (m/s)
    1.1,                    # arm_carriage    (m/s)
    math.radians(45),       # arm_yaw         (rad/s)
    math.radians(45),       # arm_elbow       (rad/s)
    math.radians(60),       # wrist_roll      (rad/s)
    math.radians(90),       # gripper_right   (rad/s)
    math.radians(90),       # gripper_left    (rad/s)
    math.radians(90),       # gripper_right2  (rad/s)
    math.radians(90),       # gripper_left2   (rad/s)
    1.1,                    # tote_slide_left (m/s)
    1.1,                    # tote_slide_right(m/s)
    math.radians(60),       # scanner_yaw     (rad/s)
    math.radians(60),       # scanner_arm2    (rad/s)
]


class TaskState(Enum):
    IDLE = auto()
    LIFT_TO_TIER = auto()
    EXTEND_SLIDE = auto()
    GRIP_TOTE = auto()
    RETRACT_SLIDE = auto()
    SCAN = auto()
    CAMERA_DETECT = auto()   # 카메라 물체 감지
    IK_APPROACH = auto()     # IK 계산 → 접근
    LOWER_TO_PICK = auto()   # 하강
    GRIP_OBJECT = auto()     # 그리퍼 닫기
    LIFT_OBJECT = auto()     # 리프트
    VLA_PICK = auto()
    ARM_HOME = auto()
    PUSH_TOTE_BACK = auto()
    RELEASE_TOTE = auto()
    RETURN_HOME = auto()
    PLACE = auto()
    COMPLETE = auto()
    ERROR = auto()


class ActionType(Enum):
    PICKUP = 1
    DROPOFF = 2
    RESTOCK = 3


# =====================================================================
# Sequencer Node
# =====================================================================

class LogisticsTaskSequencer(Node):

    def __init__(self):
        super().__init__('logistics_task_sequencer')

        # ── 기존 Parameters ──
        self.declare_parameter('robot_namespace', 'robot_01')
        self.declare_parameter('publish_rate', 10.0)
        self.declare_parameter('position_threshold', 0.2)     # ~5.7° revolute / 10cm prismatic
        self.declare_parameter('tier_heights', [0.675, 1.593, 2.5, 3.3, 4.2])
        self.declare_parameter('slot_carriage_world_offset', 0.48)
        # ── 각 층별 slot_carriage 정확한 값 (직접 캘리브레이션) ──
        self.declare_parameter('slot_targets', [0.18, 1.11, 2.0, 2.93, 3.85])
        self.declare_parameter('target_tier', 2)
        self.declare_parameter('slide_extension', 1.7)  # 실제 관절 리밋 ~1.738
        self.declare_parameter('slide_timeout', 3.0)     # 슬라이드 확장/복귀 대기 시간 (초)
        self.declare_parameter('approach_height', 2.0)   # C# approachHeight=1.5 (slot 기준 상대높이)
        self.declare_parameter('place_height', 1.7)      # slot 기준 물건 놓는 높이
        # ── 기본 그리퍼 각도 (카메라 감지 실패 시 사용) ──
        self.declare_parameter('gripper_open_angle_deg', 60.0)   # 기본 open 각도 (deg). 물체 폭 모를 때
        self.declare_parameter('gripper_close_angle_deg', 5.0)   # 기본 close 각도 (deg). 물체 폭 모를 때
        self.declare_parameter('use_vla', False)
        self.declare_parameter('vla_timeout', 30.0)

        # ── 신규 Parameters: SCARA IK ──
        self.declare_parameter('link_length1', 0.926)     # arm_yaw → elbow 거리 (m)
        self.declare_parameter('link_length2', 0.490)     # elbow → wrist 거리 (m)
        self.declare_parameter('arm_yaw_limit_deg', 120.0)   # |yaw| 최대 (degrees)
        self.declare_parameter('arm_elbow_limit_deg', 120.0) # |elbow| 최대 (실제 물리 한계=-2.094rad≈120°)

        # ── 신규 Parameters: Camera ──
        self.declare_parameter('use_camera', True)
        self.declare_parameter('camera_fov', 60.0)         # 수직 FOV (degrees)
        self.declare_parameter('camera_topic',
                               '/robot_01/gripper_camera/image/compressed')
        self.declare_parameter('camera_enable_topic',
                               '/robot_01/gripper_camera/enable')
        self.declare_parameter('camera_image_timeout', 3.0)  # 이미지 대기 (초)
        self.declare_parameter('detection_min_area', 200)    # 최소 검출 면적 (pixels)
        self.declare_parameter('camera_x_sign', 1.0)   # 카메라 X→로봇 X 부호
        self.declare_parameter('camera_z_sign', -1.0)  # 카메라 Y→로봇 Z 부호

        # ── 적응형 그리퍼 파라미터 ──
        # 카메라로 물체 폭 측정 → 물체 크기에 맞게 open/close 각도 자동 계산
        #
        # [Open 각도 계산]
        #   fraction = 물체폭 / gripper_full_open_width
        #   open = clamp(fraction × gripper_max_angle × multiplier,
        #                min_open, max_angle)
        #
        # [Close 각도 계산]
        #   close = clamp(ref_close × (물체폭 / ref_width), 2°, open-5°)
        #
        # 큰 값 = open, 작은 값 = close  (gripper 관절 특성)
        self.declare_parameter('gripper_max_angle_deg', 120.0)       # 그리퍼 물리 최대 열림 (deg)
        self.declare_parameter('gripper_full_open_width', 0.20)      # 최대 열림 시 잡을 수 있는 폭 (m)
        self.declare_parameter('gripper_open_multiplier', 1.2)       # open 각도 여유 배수 (1.1=10% 더 열림)
        self.declare_parameter('gripper_min_open_angle_deg', 5.0)    # 최소 open 각도 (deg)
        self.declare_parameter('ref_close_angle_deg', 7.5)           # 참조: 이 각도로 ref_width 물체를 쥠
        self.declare_parameter('ref_grip_width', 0.08)               # 참조: 7.5°로 쥘 수 있는 물체 폭 (m)

        # ── frac→joint 보간 (토트 네 모서리 관절 각도) ──
        # 좌상단(frac 0,0) / 우상단(1,0) / 좌하단(0,1) / 우하단(1,1)
        # 유저 캘리브레이션 값 (Unity Inspector 기준)
        # FK+IK 방식: 모서리 각도→물리좌표 보간→IK 역산 (비선형 보정)
        self.declare_parameter('corner_tl_yaw', 4.7)       # 좌상단 arm_yaw (deg)
        self.declare_parameter('corner_tl_elbow', -61.8)   # 좌상단 arm_elbow (deg)
        self.declare_parameter('corner_tl_roll', -33.7)    # 좌상단 wrist_roll (deg)
        self.declare_parameter('corner_tr_yaw', 21.3)      # 우상단 arm_yaw (deg)
        self.declare_parameter('corner_tr_elbow', -93.8)   # 우상단 arm_elbow (deg)
        self.declare_parameter('corner_tr_roll', -14.5)    # 우상단 wrist_roll (deg)
        self.declare_parameter('corner_bl_yaw', 32.4)      # 좌하단 arm_yaw (deg)
        self.declare_parameter('corner_bl_elbow', -30.0)   # 좌하단 arm_elbow (deg)
        self.declare_parameter('corner_bl_roll', 87.0)     # 좌하단 wrist_roll (deg)
        self.declare_parameter('corner_br_yaw', 39.8)      # 우하단 arm_yaw (deg)
        self.declare_parameter('corner_br_elbow', -66.3)   # 우하단 arm_elbow (deg)
        self.declare_parameter('corner_br_roll', -26.88)   # 우하단 wrist_roll (deg)

        # ── 신규 Parameters: Scanner ──
        self.declare_parameter('scanner_rgb_topic',
                               '/robot_01/scanner_camera/image/compressed')
        self.declare_parameter('scanner_depth_topic',
                               '/robot_01/scanner_camera/depth/compressed')
        self.declare_parameter('scanner_enable_topic',
                               '/robot_01/scanner_camera/enable')
        self.declare_parameter('scanner_max_depth', 2.2)         # depth 이미지 최대 거리 (m)
        self.declare_parameter('scanner_height_above_tote', 1.925) # 스캔 자세에서 토트 바닥까지 거리 (m)
        self.declare_parameter('scanner_yaw_deg', 80.0)             # degrees
        self.declare_parameter('scanner_arm2_deg', -80.0)          # degrees

        # ── 동적 높이 파라미터 ──
        self.declare_parameter('pick_carriage_height', 1.5)      # 동적 계산 실패 시 fallback arm 값
        self.declare_parameter('pick_height_offset', 0.15)       # 미사용 (레거시)
        self.declare_parameter('gripper_tip_offset', 0.41)       # pick 시 tip_Y - obj_Y 목표값 (m). tier=2 캘리브레이션
        self.declare_parameter('place_height_offset', 0.6)       # place arm = pick_h + 이 값 (m)
        self.declare_parameter('arm_carriage_min', -1.0)         # arm_carriage 하한 (Unity joint limit)
        self.declare_parameter('arm_carriage_max', 4.5)          # arm_carriage 상한
        self.declare_parameter('wrist_roll_ratio', 1.1)        # 가로/세로 판정 비율 (w*ratio < d → 세로)
        self.declare_parameter('approach_offset', 0.5)         # pick 하강 전 접근 높이 오프셋 (m)

        # ── Place 위치 (opened box — 토트 반대편) ──
        self.declare_parameter('place_yaw_deg', -25)       # place arm1 각도 (기본/중앙)
        self.declare_parameter('place_elbow_deg', 60.0)      # place arm2 각도 (기본/중앙)
        self.declare_parameter('place_roll_deg', 0.0)        # place wrist_roll
        self.declare_parameter('place_carriage_h', 1.5)      # place 높이
        # Place 분산 위치 (yaw_deg, elbow_deg) 리스트 — 순환하며 다른 위치에 놓음
        self.declare_parameter('place_positions', [
            -20.0, 50.0,   # 위치 1 (좌측 가까이)
            -25.0, 60.0,   # 위치 2 (중앙)
            -30.0, 70.0,   # 위치 3 (우측 멀리)
            -20.0, 70.0,   # 위치 4 (좌측 멀리)
            -30.0, 50.0,   # 위치 5 (우측 가까이)
        ])

        # ── Read Parameters ──
        self.robot_ns = self.get_parameter('robot_namespace').value
        self.publish_rate = self.get_parameter('publish_rate').value
        self.threshold = self.get_parameter('position_threshold').value
        self.tier_heights = self.get_parameter('tier_heights').value
        self.slot_offset = self.get_parameter('slot_carriage_world_offset').value
        self.slot_targets = self.get_parameter('slot_targets').value
        self.target_tier = self.get_parameter('target_tier').value
        self.slide_ext = self.get_parameter('slide_extension').value
        self.slide_timeout = self.get_parameter('slide_timeout').value
        self.approach_h = self.get_parameter('approach_height').value
        self.place_h = self.get_parameter('place_height').value
        self.grip_open = math.radians(self.get_parameter('gripper_open_angle_deg').value)
        self.grip_close = math.radians(self.get_parameter('gripper_close_angle_deg').value)
        self.use_vla = self.get_parameter('use_vla').value
        self.vla_timeout = self.get_parameter('vla_timeout').value

        # 동적 높이 파라미터
        self.gripper_tip_offset = self.get_parameter('gripper_tip_offset').value
        self.place_height_offset = self.get_parameter('place_height_offset').value
        self.arm_min = self.get_parameter('arm_carriage_min').value
        self.arm_max = self.get_parameter('arm_carriage_max').value
        self.wrist_roll_ratio = self.get_parameter('wrist_roll_ratio').value
        self.approach_offset = self.get_parameter('approach_offset').value

        self.L1 = self.get_parameter('link_length1').value
        self.L2 = self.get_parameter('link_length2').value
        self.yaw_limit = math.radians(self.get_parameter('arm_yaw_limit_deg').value)
        self.elbow_limit = math.radians(self.get_parameter('arm_elbow_limit_deg').value)

        # 관절 한계 적용 시 실효 도달거리 계산
        # robot_elbow ∈ [-elbow_limit, 0]
        # D² = L1² + L2² - 2·L1·L2·cos(E)
        # E=0 → D=|L1-L2| (최소, 접힘), E=-limit → D=max
        self.effective_min_reach = abs(self.L1 - self.L2)
        cos_E_max = math.cos(-self.elbow_limit)  # cos(-120°) = -0.5
        self.effective_reach = math.sqrt(
            self.L1**2 + self.L2**2 - 2*self.L1*self.L2*cos_E_max)

        self.use_camera = self.get_parameter('use_camera').value
        self.camera_fov = self.get_parameter('camera_fov').value
        # 카메라 토픽: 기본값이 robot_01 하드코딩이면 robot_ns로 치환
        self.camera_topic = self.get_parameter('camera_topic').value.replace(
            '/robot_01/', f'/{self.robot_ns}/')
        self.camera_enable_topic = self.get_parameter('camera_enable_topic').value.replace(
            '/robot_01/', f'/{self.robot_ns}/')
        self.camera_image_timeout = self.get_parameter('camera_image_timeout').value
        self.detection_min_area = self.get_parameter('detection_min_area').value
        self.cam_x_sign = self.get_parameter('camera_x_sign').value
        self.cam_z_sign = self.get_parameter('camera_z_sign').value

        self.gripper_max_angle = math.radians(self.get_parameter('gripper_max_angle_deg').value)
        self.gripper_full_open_width = self.get_parameter('gripper_full_open_width').value
        self.gripper_open_mult = self.get_parameter('gripper_open_multiplier').value
        self.gripper_min_open = math.radians(self.get_parameter('gripper_min_open_angle_deg').value)
        self.ref_close = math.radians(self.get_parameter('ref_close_angle_deg').value)
        self.ref_width = self.get_parameter('ref_grip_width').value

        self.corner_tl = (self.get_parameter('corner_tl_yaw').value,
                          self.get_parameter('corner_tl_elbow').value,
                          self.get_parameter('corner_tl_roll').value)
        self.corner_tr = (self.get_parameter('corner_tr_yaw').value,
                          self.get_parameter('corner_tr_elbow').value,
                          self.get_parameter('corner_tr_roll').value)
        self.corner_bl = (self.get_parameter('corner_bl_yaw').value,
                          self.get_parameter('corner_bl_elbow').value,
                          self.get_parameter('corner_bl_roll').value)
        self.corner_br = (self.get_parameter('corner_br_yaw').value,
                          self.get_parameter('corner_br_elbow').value,
                          self.get_parameter('corner_br_roll').value)

        self.place_yaw = math.radians(self.get_parameter('place_yaw_deg').value)
        self.place_elbow = math.radians(self.get_parameter('place_elbow_deg').value)
        self.place_roll = math.radians(self.get_parameter('place_roll_deg').value)
        self.place_carriage_h = self.get_parameter('place_carriage_h').value

        # Place 분산 위치 파싱: [yaw1, elb1, yaw2, elb2, ...] → [(yaw1,elb1), ...]
        raw_positions = self.get_parameter('place_positions').value
        self.place_positions = []
        for i in range(0, len(raw_positions) - 1, 2):
            self.place_positions.append((
                math.radians(raw_positions[i]),
                math.radians(raw_positions[i + 1])))
        self._place_index = 0  # 순환 카운터

        self.pick_carriage_h = self.get_parameter('pick_carriage_height').value
        self.pick_height_offset = self.get_parameter('pick_height_offset').value

        # 스캐너 토픽: 기본값이 robot_01 하드코딩이면 robot_ns로 치환
        self.scanner_rgb_topic = self.get_parameter('scanner_rgb_topic').value.replace(
            '/robot_01/', f'/{self.robot_ns}/')
        self.scanner_depth_topic = self.get_parameter('scanner_depth_topic').value.replace(
            '/robot_01/', f'/{self.robot_ns}/')
        self.scanner_enable_topic = self.get_parameter('scanner_enable_topic').value.replace(
            '/robot_01/', f'/{self.robot_ns}/')
        self.scanner_max_depth = self.get_parameter('scanner_max_depth').value
        self.scanner_h_above_tote = self.get_parameter('scanner_height_above_tote').value
        self.scanner_yaw_rad = math.radians(self.get_parameter('scanner_yaw_deg').value)
        self.scanner_arm2_rad = math.radians(self.get_parameter('scanner_arm2_deg').value)

        # ── Joint lookup ──
        self._joint_name_to_idx = {n: i for i, n in enumerate(SEQ_JOINT_NAMES)}

        # ── State ──
        self.state = TaskState.IDLE
        self.current_joints = np.zeros(NUM_JOINTS, dtype=np.float32)
        self.target_joints = np.zeros(NUM_JOINTS, dtype=np.float32)
        self.commanded_joints = np.zeros(NUM_JOINTS, dtype=np.float32)  # 보간 출력
        self._joint_speeds = np.array(JOINT_SPEEDS, dtype=np.float32)
        self._received_joint_set = set()  # Unity에서 피드백 오는 관절 이름들
        self.joints_received = False
        self._initial_synced = False  # 첫 수신 시 target 동기화 플래그
        self._last_publish_time = time.time()  # 실제 dt 계산용
        self._missing_joints_warned = False  # 누락 관절 경고 1회만
        self._start_time = time.time()  # 노드 시작 시각
        self._sync_timeout_warned = False  # 동기화 타임아웃 경고 1회
        self.task_lock = threading.Lock()
        self.vla_active = False

        # ── Camera state (Gripper) ──
        self._latest_image = None
        self._image_lock = threading.Lock()
        self._image_stamp = 0.0

        # ── Camera state (Scanner) ──
        self._scanner_rgb = None
        self._scanner_depth = None
        self._scanner_lock = threading.Lock()
        self._scanner_rgb_stamp = 0.0
        self._scanner_depth_stamp = 0.0

        # ── Scanner 분석 결과 (Step 9 → Step 10-11에서 사용) ──
        self._scan_result = None  # dict: {pick_height, objects, best_object}
        self._last_open_angle = self.grip_open  # place에서 사용

        # ── Tote object query (Unity fallback) ──
        self._tote_objects = None   # JSON string
        self._tote_objects_lock = threading.Lock()
        self._tote_objects_stamp = 0.0

        # ── Subscribers ──
        # ReentrantCallbackGroup: 타이머와 구독 콜백이 병렬 실행 가능
        self._sub_cb_group = ReentrantCallbackGroup()

        self.joint_sub = self.create_subscription(
            JointState, f'/{self.robot_ns}/joint_states',
            self._joint_state_cb, 10,
            callback_group=self._sub_cb_group)

        self.task_sub = self.create_subscription(
            String, f'/{self.robot_ns}/task_command',
            self._task_command_cb, 10,
            callback_group=self._sub_cb_group)

        # Unity에서 토트 내 물체 위치 수신 (스캐너 실패 시 fallback)
        self.tote_objects_sub = self.create_subscription(
            String, f'/{self.robot_ns}/tote_objects',
            self._tote_objects_cb, 10,
            callback_group=self._sub_cb_group)

        if self.use_camera and HAS_CV2:
            self.camera_sub = self.create_subscription(
                CompressedImage, self.camera_topic,
                self._camera_image_cb, 10,
                callback_group=self._sub_cb_group)
            self.scanner_rgb_sub = self.create_subscription(
                CompressedImage, self.scanner_rgb_topic,
                self._scanner_rgb_cb, 10,
                callback_group=self._sub_cb_group)
            self.scanner_depth_sub = self.create_subscription(
                CompressedImage, self.scanner_depth_topic,
                self._scanner_depth_cb, 10,
                callback_group=self._sub_cb_group)
            self.get_logger().info(f"  Gripper cam: {self.camera_topic}")
            self.get_logger().info(f"  Scanner RGB: {self.scanner_rgb_topic}")
            self.get_logger().info(f"  Scanner Depth: {self.scanner_depth_topic}")

        # ── Publishers ──
        self.joint_pub = self.create_publisher(
            JointState, f'/{self.robot_ns}/joint_cmds', 10)

        self.status_pub = self.create_publisher(
            String, f'/{self.robot_ns}/task_status', 10)

        self.tote_grip_pub = self.create_publisher(
            String, f'/{self.robot_ns}/tote_grip', 10)

        self.tote_query_pub = self.create_publisher(
            String, f'/{self.robot_ns}/tote_objects_query', 10)

        self.vla_enable_pub = self.create_publisher(
            String, '/vla_control', 10)

        self.camera_enable_pub = self.create_publisher(
            Bool, self.camera_enable_topic, 10)

        self.scanner_enable_pub = self.create_publisher(
            Bool, self.scanner_enable_topic, 10)

        # ── Services (giraffe_robot action_executor 연동) ──
        self._task_done_event = threading.Event()
        self._task_result_success = False
        self._task_result_msg = ''

        self._srv_cb_group = ReentrantCallbackGroup()
        self.pickup_srv = self.create_service(
            Trigger, f'/{self.robot_ns}/task_pickup',
            self._handle_pickup_srv, callback_group=self._srv_cb_group)
        self.dropoff_srv = self.create_service(
            Trigger, f'/{self.robot_ns}/task_dropoff',
            self._handle_dropoff_srv, callback_group=self._srv_cb_group)
        self.restock_srv = self.create_service(
            Trigger, f'/{self.robot_ns}/task_restock',
            self._handle_restock_srv, callback_group=self._srv_cb_group)

        # ── Timer ──
        self.timer = self.create_timer(1.0 / self.publish_rate, self._publish_joints)

        self.get_logger().info("=== LogisticsTaskSequencer v2 (Camera+IK) ===")
        self.get_logger().info(f"  Robot: {self.robot_ns}")
        self.get_logger().info(f"  Mode: {'VLA' if self.use_vla else ('Camera+IK' if self.use_camera else 'Rule-based')}")
        self.get_logger().info(f"  SCARA: L1={self.L1:.3f} L2={self.L2:.3f} reach=[{self.effective_min_reach:.3f}, {self.effective_reach:.3f}]m")
        self.get_logger().info(f"  Gripper Cam: fov={self.camera_fov}° topic={self.camera_topic}")
        self.get_logger().info(f"  Scanner: height={self.scanner_h_above_tote}m max_depth={self.scanner_max_depth}m")
        self.get_logger().info(f"  Tier: {self.target_tier} / heights={self.tier_heights}")
        self.get_logger().info(f"  Waiting for /{self.robot_ns}/task_command or services...")

    # =================================================================
    # Callbacks
    # =================================================================

    def _joint_state_cb(self, msg):
        if msg.name is None or msg.position is None:
            return
        with self.task_lock:
            for i, name in enumerate(msg.name):
                if name in self._joint_name_to_idx and i < len(msg.position):
                    idx = self._joint_name_to_idx[name]
                    self.current_joints[idx] = msg.position[i]
                    self._received_joint_set.add(name)

        # 초기 동기화: 관절 절반 이상 수신해야 실행 (부분 0 복사 방지)
        min_joints = max(NUM_JOINTS // 2, 1)
        if not self._initial_synced and len(self._received_joint_set) >= min_joints:
            with self.task_lock:
                self.target_joints = self.current_joints.copy()
                self.commanded_joints = self.current_joints.copy()
            self._initial_synced = True
            self.get_logger().info(
                f"[SEQ] Initial sync: {len(self._received_joint_set)} joints "
                f"({', '.join(sorted(self._received_joint_set))})")

        # 누락 관절 경고 (첫 동기화 후 1초 대기, 1회만)
        if (self._initial_synced and not self._missing_joints_warned
                and len(self._received_joint_set) > 2):
            missing = set(SEQ_JOINT_NAMES) - self._received_joint_set
            if missing:
                self.get_logger().warn(
                    f"[SEQ] !! Missing joints (Unity에서 피드백 안 옴): "
                    f"{', '.join(sorted(missing))}  "
                    f"→ ROS2JointStateSubscriber Inspector 매핑 확인!")
            self._missing_joints_warned = True

        self.joints_received = True

    def _task_command_cb(self, msg):
        cmd = msg.data.strip().lower()
        self.get_logger().info(f"[CMD] Received: '{cmd}'")

        if self.state != TaskState.IDLE:
            self.get_logger().warn(f"[CMD] Busy (state={self.state.name}), ignoring")
            return

        parts = cmd.split(':')
        action = parts[0]
        for p in parts[1:]:
            if p.startswith('tier='):
                try:
                    self.target_tier = int(p.split('=')[1])
                except ValueError:
                    pass

        if action == 'pickup':
            self._start_task(ActionType.PICKUP)
        elif action == 'dropoff':
            self._start_task(ActionType.DROPOFF)
        elif action == 'restock':
            self._start_task(ActionType.RESTOCK)
        else:
            self.get_logger().warn(f"[CMD] Unknown: {cmd}")

    # ── Service handlers (giraffe_robot action_executor 연동) ──

    def _handle_task_srv(self, action: 'ActionType', request, response):
        """공통 서비스 핸들러: 작업 시작 → 완료 대기 → 응답"""
        if self.state != TaskState.IDLE:
            response.success = False
            response.message = f'Busy (state={self.state.name})'
            return response

        self._task_done_event.clear()
        self._start_task(action)

        # 시퀀스 완료까지 대기 (최대 120초)
        done = self._task_done_event.wait(timeout=120.0)
        if not done:
            response.success = False
            response.message = 'Timeout (120s)'
        else:
            response.success = self._task_result_success
            response.message = self._task_result_msg
        return response

    def _handle_pickup_srv(self, request, response):
        self.get_logger().info('[SRV] task_pickup called')
        return self._handle_task_srv(ActionType.PICKUP, request, response)

    def _handle_dropoff_srv(self, request, response):
        self.get_logger().info('[SRV] task_dropoff called')
        return self._handle_task_srv(ActionType.DROPOFF, request, response)

    def _handle_restock_srv(self, request, response):
        self.get_logger().info('[SRV] task_restock called')
        return self._handle_task_srv(ActionType.RESTOCK, request, response)

    def _tote_objects_cb(self, msg):
        """Unity에서 토트 내 물체 목록 수신"""
        with self._tote_objects_lock:
            self._tote_objects = msg.data
            self._tote_objects_stamp = time.time()

    def _query_tote_objects(self, timeout=3.0):
        """Unity에 토트 내 물체 위치 쿼리 → JSON 파싱하여 리스트 반환.
        새 JSON 포맷: {px,py,pz, rx,ry,rz, fx,fy,fz, objects:[...]}
          - px/py/pz: arm pivot 월드 좌표
          - rx/ry/rz: arm_carriage의 world right 벡터 (IK +x 방향)
          - fx/fy/fz: arm_carriage의 world forward 벡터 (IK +z 방향)
          - objects: [{name, wx,wy,wz, width,height,depth}, ...]
        Returns: list of {name, x, y, z, width, height, depth} (IK 좌표) or None
        """
        with self._tote_objects_lock:
            self._tote_objects = None
            self._tote_objects_stamp = 0.0

        msg = String()
        msg.data = "query"
        self.tote_query_pub.publish(msg)

        t0 = time.time()
        while time.time() - t0 < timeout:
            with self._tote_objects_lock:
                if self._tote_objects is not None and self._tote_objects_stamp > t0:
                    try:
                        import json
                        raw = self._tote_objects
                        self.get_logger().info(
                            f"[TOTE_QUERY] Raw ({len(raw)} chars): {raw[:300]}")
                        data = json.loads(raw)
                        return self._parse_tote_response(data)
                    except Exception as e:
                        raw = self._tote_objects
                        self.get_logger().warn(
                            f"[TOTE_QUERY] JSON parse error: {e}\n"
                            f"  Raw: {raw[:500] if raw else 'None'}")
                        return None
            time.sleep(0.1)

        self.get_logger().warn("[TOTE_QUERY] Timeout")
        return None

    def _parse_tote_response(self, data):
        """Unity JSON 응답 → IK 좌표 리스트 변환.
        월드 좌표 + arm_carriage right/forward 벡터로 IK 좌표 직접 계산.
        """
        # 새 포맷 (dict with objects)
        if isinstance(data, dict) and 'objects' in data:
            px, py, pz = data['px'], data['py'], data['pz']
            # arm_carriage의 right/forward 벡터 (world space)
            rx, ry, rz = data['rx'], data['ry'], data['rz']
            fx, fy, fz = data['fx'], data['fy'], data['fz']

            # 디버그용 저장 (IK→월드 역변환에 사용)
            self._last_pivot = (px, py, pz)

            # wrist_roll 실제 월드 좌표 (C# 디버깅 빌드에서만 존재)
            if 'tx' in data:
                tx, ty, tz = data['tx'], data['ty'], data['tz']
                self._last_tip_world = (tx, ty, tz)
                self.get_logger().info(
                    f"[TOTE_QUERY] wrist_roll world=({tx:.3f},{ty:.3f},{tz:.3f})")
            self._last_right = (rx, ry, rz)
            self._last_forward = (fx, fy, fz)

            self.get_logger().info(
                f"[TOTE_QUERY] pivot=({px:.2f},{py:.2f},{pz:.2f})"
                f" right=({rx:.3f},{ry:.3f},{rz:.3f})"
                f" fwd=({fx:.3f},{fy:.3f},{fz:.3f})")

            objects = []
            for obj in data['objects']:
                # 월드 오프셋 (pivot → object)
                dx = obj['wx'] - px
                dy = obj['wy'] - py
                dz = obj['wz'] - pz

                # IK 좌표: arm은 yaw=0일 때 arm_carriage.forward 방향으로 전진
                # IK +z (전방) = arm_carriage.forward,  IK +x (측방) = arm_carriage.right
                ik_z = fx * dx + fy * dy + fz * dz            # forward = IK 전방
                ik_x = rx * dx + ry * dy + rz * dz             # right = IK 측방
                ik_y = dy  # 높이 차이 (참고용)

                self.get_logger().info(
                    f"[TOTE_QUERY] {obj['name']}: "
                    f"world=({obj['wx']:.2f},{obj['wy']:.2f},{obj['wz']:.2f}) "
                    f"offset=({dx:.3f},{dy:.3f},{dz:.3f}) "
                    f"→ IK=({ik_x:.3f},{ik_z:.3f})")

                objects.append({
                    'name': obj['name'],
                    'x': ik_x,
                    'y': ik_y,
                    'z': ik_z,
                    'wx': obj['wx'],
                    'wy': obj['wy'],
                    'wz': obj['wz'],
                    'width': obj.get('width', 0.08),
                    'height': obj.get('height', 0.08),
                    'depth': obj.get('depth', 0.08),
                })

            self.get_logger().info(f"[TOTE_QUERY] Parsed {len(objects)} objects (new format)")
            return objects

        # 구 포맷 호환 (list of dicts with x,y,z)
        if isinstance(data, list):
            self.get_logger().info(f"[TOTE_QUERY] Parsed {len(data)} objects (legacy format)")
            return data

        self.get_logger().warn(f"[TOTE_QUERY] Unknown format: {type(data)}")
        return None

    def _camera_image_cb(self, msg):
        """그리퍼 카메라 이미지 수신 콜백"""
        with self._image_lock:
            self._latest_image = bytes(msg.data)
            self._image_stamp = time.time()

    def _scanner_rgb_cb(self, msg):
        """스캐너 RGB 이미지 수신 콜백"""
        with self._scanner_lock:
            self._scanner_rgb = bytes(msg.data)
            self._scanner_rgb_stamp = time.time()

    def _scanner_depth_cb(self, msg):
        """스캐너 Depth 이미지 수신 콜백"""
        with self._scanner_lock:
            self._scanner_depth = bytes(msg.data)
            self._scanner_depth_stamp = time.time()

    # =================================================================
    # Joint Publishing
    # =================================================================

    def _publish_joints(self):
        if self.vla_active:
            return

        # joint_state 피드백 수신 전에는 publishing 금지
        # → 0을 보내서 관절이 현재 위치에서 급격히 0으로 복귀하는 것 방지
        if not self._initial_synced:
            elapsed = time.time() - self._start_time
            if elapsed < 10.0:
                return  # 10초간 피드백 대기 (3초→10초 확장)
            elif not self._sync_timeout_warned:
                self._sync_timeout_warned = True
                self.get_logger().warn(
                    "[SEQ] !! joint_states 10초간 미수신! "
                    "ROS2JointStatePublisher 확인 필요.")
                # 피드백 없이 강제 시작하되, IDLE이면 publishing 안 함
                self._initial_synced = True

        # IDLE 상태에서는 publishing 하지 않음 (진동 방지)
        # 작업 중일 때만 관절 명령 발행
        if self.state == TaskState.IDLE:
            return

        # MoveTowards 보간: commanded → target 방향으로 speed*dt 만큼 이동
        with self.task_lock:
            now = time.time()
            dt = min(now - self._last_publish_time, 0.5)  # 실제 경과시간 (최대 0.5s 캡)
            self._last_publish_time = now
            diff = self.target_joints - self.commanded_joints
            max_step = self._joint_speeds * dt
            # 차이가 max_step 이내면 target 도달, 아니면 step만큼 이동
            arrived_mask = np.abs(diff) <= max_step
            self.commanded_joints = np.where(
                arrived_mask,
                self.target_joints,
                self.commanded_joints + np.sign(diff) * max_step
            )
            positions = self.commanded_joints.tolist()

        # tote_slide_right는 기계적 연동 → 명령 제외
        pub_names = []
        pub_positions = []
        for i, name in enumerate(SEQ_JOINT_NAMES):
            if name == 'tote_slide_right':
                continue
            pub_names.append(name)
            pub_positions.append(positions[i])

        msg = JointState()
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.name = pub_names
        msg.position = pub_positions
        self.joint_pub.publish(msg)

    def _has_arrived(self):
        with self.task_lock:
            # 1) commanded가 target에 도달했는지 (보간 완료)
            cmd_diff = np.abs(self.commanded_joints - self.target_joints)
            if not np.all(cmd_diff < 0.001):
                return False

            # 2) Unity에서 피드백 오는 관절만 실제 도착 체크
            #    피드백 없으면 commanded 도달만으로 통과 (deadlock 방지)
            #    tote_slide_right는 left에 연동 → 독립 체크 제외
            skip_joints = {'tote_slide_right'}
            if self._received_joint_set:
                for name in self._received_joint_set:
                    if name in skip_joints:
                        continue
                    if name in self._joint_name_to_idx:
                        idx = self._joint_name_to_idx[name]
                        if abs(self.current_joints[idx] - self.target_joints[idx]) >= self.threshold:
                            return False
        return True

    def _wait_for_arrival(self, timeout=30.0):
        t0 = time.time()
        last_diag = t0
        while rclpy.ok() and time.time() - t0 < timeout:
            if self._has_arrived():
                return True
            now = time.time()
            if now - last_diag > 3.0:  # 3초마다 진단 로그
                self._log_blocked_joints()
                last_diag = now
            time.sleep(0.05)  # 20Hz 체크 (create_rate 사용 금지)
        self._log_blocked_joints()  # 타임아웃 직전 최종 상태
        self.get_logger().warn(f"[SEQ] Arrival timeout ({timeout}s)")
        return False

    def _log_blocked_joints(self):
        """어떤 관절이 아직 도착하지 않았는지 상세 로그"""
        blocked = []
        for name in SEQ_JOINT_NAMES:
            idx = self._joint_name_to_idx[name]
            tgt = self.target_joints[idx]
            cmd = self.commanded_joints[idx]
            cur = self.current_joints[idx]
            in_set = name in self._received_joint_set

            cmd_ok = abs(cmd - tgt) < 0.001
            phys_ok = abs(cur - tgt) < self.threshold if in_set else True

            if not cmd_ok or not phys_ok:
                if not cmd_ok:
                    blocked.append(f"{name}(cmd={cmd:.3f}→tgt={tgt:.3f})")
                else:
                    mark = '' if in_set else '!NO_FB'
                    blocked.append(f"{name}(cur={cur:.3f}→tgt={tgt:.3f}{mark})")

        if blocked:
            self.get_logger().info(f"[WAIT] Blocked: {', '.join(blocked)}")

    def _set_target(self, **kwargs):
        with self.task_lock:
            for name, value in kwargs.items():
                if name in self._joint_name_to_idx:
                    self.target_joints[self._joint_name_to_idx[name]] = float(value)

    def _set_all_targets(self, positions):
        with self.task_lock:
            self.target_joints = np.array(positions[:NUM_JOINTS], dtype=np.float32)

    def _send_tote_grip(self, command: str):
        msg = String()
        msg.data = command
        self.tote_grip_pub.publish(msg)
        self.get_logger().info(f"[TOTE] {command}")

    def _publish_status(self, status: str):
        msg = String()
        msg.data = status
        self.status_pub.publish(msg)
        self.get_logger().info(f"[STATUS] {status}")

    # =================================================================
    # SCARA 2D IK  (C# SolveSCARA_IK → Python)
    # =================================================================

    def _solve_scara_ik(self, target_x, target_z):
        """
        2D SCARA IK: 로봇 로컬 XZ 좌표 → (yaw_rad, robot_elbow_rad)

        target_x: 피벗 기준 좌우 (m)
        target_z: 피벗 기준 전방 (m)

        FK 관계 (elbow=0일 때 L2가 L1 반대방향 = 접힌 상태):
          x = L1·sin(yaw) - L2·sin(yaw + robot_elbow)
          z = L1·cos(yaw) - L2·cos(yaw + robot_elbow)

        Returns: (yaw, robot_elbow) in radians — 로봇 관절 규격
        """
        D = math.sqrt(target_x ** 2 + target_z ** 2)
        Dmax = self.L1 + self.L2
        Dmin = abs(self.L1 - self.L2)

        if D > Dmax:
            self.get_logger().warn(f"[IK] Out of reach: D={D:.3f} > {Dmax:.3f}")
            D = Dmax - 0.001
        elif D < Dmin:
            D = Dmin + 0.001

        # 코사인 법칙: D² = L1² + L2² - 2·L1·L2·cos(E)
        cos_E = (self.L1**2 + self.L2**2 - D**2) / (2 * self.L1 * self.L2)
        cos_E = max(-1.0, min(1.0, cos_E))
        robot_elbow = -math.acos(cos_E)  # 항상 ≤ 0

        phi = math.atan2(target_x, target_z)
        beta = math.atan2(
            self.L2 * math.sin(robot_elbow),
            self.L1 - self.L2 * math.cos(robot_elbow))

        yaw = phi + beta

        self.get_logger().info(
            f"[IK] target=({target_x:.3f}, {target_z:.3f}) D={D:.3f}"
            f" → yaw={math.degrees(yaw):.1f}° elbow={math.degrees(robot_elbow):.1f}°")
        return yaw, robot_elbow

    def _scara_fk(self, yaw_rad, elbow_rad):
        """SCARA 순운동학: (yaw, elbow) → (x, z) 물리 좌표
        elbow=0 → L2가 L1 반대방향 (접힌 상태)"""
        x = self.L1 * math.sin(yaw_rad) - self.L2 * math.sin(yaw_rad + elbow_rad)
        z = self.L1 * math.cos(yaw_rad) - self.L2 * math.cos(yaw_rad + elbow_rad)
        return x, z

    # =================================================================
    # Camera Detection (OpenCV)
    # =================================================================

    def _enable_camera(self, on: bool):
        """그리퍼 카메라 ON/OFF (3회 전송으로 메시지 유실 방지)"""
        msg = Bool()
        msg.data = on
        for _ in range(3):
            self.camera_enable_pub.publish(msg)
            time.sleep(0.05)
        self.get_logger().info(f"[CAM] {'ON' if on else 'OFF'}")
        if on:
            # 이미지 버퍼 클리어
            with self._image_lock:
                self._latest_image = None
                self._image_stamp = 0.0

    def _wait_for_image(self, timeout=None):
        """카메라 이미지 수신 대기. 디코딩된 numpy array 반환 또는 None."""
        if timeout is None:
            timeout = self.camera_image_timeout
        t0 = time.time()
        while time.time() - t0 < timeout:
            with self._image_lock:
                if self._latest_image is not None and self._image_stamp > t0:
                    np_arr = np.frombuffer(self._latest_image, np.uint8)
                    image = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
                    return image
            time.sleep(0.1)
        self.get_logger().warn("[CAM] Image timeout")
        return None

    def _detect_object(self, image):
        """
        카메라 이미지에서 가장 큰 유채색 물체를 검출.

        Returns:
            (cx, cy, w, h, area) — 픽셀 좌표 + 바운딩 박스
            또는 None (미검출)
        """
        if image is None:
            return None

        hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)

        # 유채색 물체 검출 (토트 내부는 무채색/회색)
        # 채도(S) > 40 && 명도(V) > 40 → 색이 있는 물체
        mask = cv2.inRange(hsv, (0, 40, 40), (180, 255, 255))

        # 모폴로지 정리
        kernel = np.ones((5, 5), np.uint8)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)

        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not contours:
            self.get_logger().warn("[CAM] No objects detected")
            return None

        # 가장 큰 컨투어 = 가장 눈에 띄는 물체
        largest = max(contours, key=cv2.contourArea)
        area = cv2.contourArea(largest)

        if area < self.detection_min_area:
            self.get_logger().warn(f"[CAM] Object too small: area={area:.0f} < {self.detection_min_area}")
            return None

        x, y, w, h = cv2.boundingRect(largest)
        cx = x + w / 2.0
        cy = y + h / 2.0

        self.get_logger().info(
            f"[CAM] Detected: center=({cx:.0f},{cy:.0f}) "
            f"bbox={w}x{h} area={area:.0f}")
        return cx, cy, w, h, area

    def _pixel_to_world_offset(self, cx, cy, img_w, img_h, camera_height):
        """
        픽셀 좌표 → 카메라 바로 아래 기준 월드 XZ 오프셋 (m).
        카메라가 수직 하방을 향한다고 가정.

        Args:
            cx, cy: 물체 중심 (pixels)
            img_w, img_h: 이미지 해상도
            camera_height: 카메라 → 물체 수직 거리 (m)

        Returns:
            (offset_x, offset_z) — 로봇 로컬 좌표계 오프셋
        """
        fov_rad = math.radians(self.camera_fov)

        # 해당 높이에서 이미지가 커버하는 실제 크기 (pinhole model)
        plane_h = 2.0 * camera_height * math.tan(fov_rad / 2.0)
        plane_w = plane_h * (img_w / img_h)

        # 이미지 중심 기준 정규화 (-0.5 ~ +0.5)
        nx = (cx / img_w) - 0.5
        ny = (cy / img_h) - 0.5

        # 월드 오프셋 (부호: 카메라 마운팅에 따라 조정)
        offset_x = nx * plane_w * self.cam_x_sign
        offset_z = ny * plane_h * self.cam_z_sign

        self.get_logger().info(
            f"[CAM] pixel→world: ({cx:.0f},{cy:.0f}) → "
            f"offset=({offset_x:.4f}, {offset_z:.4f})m  "
            f"plane={plane_w:.3f}x{plane_h:.3f}m  height={camera_height:.3f}m")
        return offset_x, offset_z

    def _estimate_object_width(self, bbox_w, img_w, camera_height, img_h=None):
        """바운딩 박스 폭(pixels) → 월드 폭(m) 변환"""
        if img_h is None:
            img_h = img_w  # fallback: 정사각형 가정
        fov_rad = math.radians(self.camera_fov)
        plane_h = 2.0 * camera_height * math.tan(fov_rad / 2.0)
        plane_w = plane_h * (img_w / img_h)  # aspect ratio 반영
        world_w = bbox_w * (plane_w / img_w)
        return max(world_w, 0.01)

    # 실측 그리퍼 캘리브레이션: (각도(deg), 핑거 간격(m))
    _GRIP_CAL = [
        (0, 0.068), (15, 0.159), (30, 0.246), (45, 0.321),
        (60, 0.378), (90, 0.426),
    ]

    def _width_to_angle(self, width_m):
        """실측 보간: 핑거 간격(m) → 그리퍼 각도(rad). 90° 이후 좁아지므로 90° 제한."""
        cal = self._GRIP_CAL
        if width_m <= cal[0][1]:
            return math.radians(cal[0][0])
        for i in range(1, len(cal)):
            if width_m <= cal[i][1]:
                # 선형 보간
                d0, w0 = cal[i-1]
                d1, w1 = cal[i]
                t = (width_m - w0) / (w1 - w0)
                return math.radians(d0 + t * (d1 - d0))
        return math.radians(cal[-1][0])  # 90° max

    def _angle_to_width(self, angle_rad):
        """실측 보간: 그리퍼 각도(rad) → 핑거 간격(m)."""
        deg = math.degrees(abs(angle_rad))
        cal = self._GRIP_CAL
        if deg <= cal[0][0]:
            return cal[0][1]
        for i in range(1, len(cal)):
            if deg <= cal[i][0]:
                d0, w0 = cal[i-1]
                d1, w1 = cal[i]
                t = (deg - d0) / (d1 - d0)
                return w0 + t * (w1 - w0)
        return cal[-1][1]

    def _compute_gripper_angles(self, obj_world_width):
        """
        물체 폭(m) → 적응형 그리퍼 open/close 각도 (rad).
        실측 캘리브레이션 기반 — 각도↔핑거 간격 비선형 보간.

        큰 각도 = 열림 / 작은 각도 = 닫힘 (gripper 관절 특성)
        right: +open(열림) → +close(닫힘)
        left:  -open(열림) → -close(닫힘)
        """
        margin = 0.03  # 3cm 여유
        open_width = obj_world_width + margin
        open_angle = self._width_to_angle(open_width)

        # Close: 접착 모드에서는 꽉 쥘 필요 없음 — 물체 폭의 80%로 닫기
        # (너무 작으면 핑거끼리 충돌)
        close_width = max(obj_world_width * 0.8, 0.10)
        close_angle = self._width_to_angle(close_width)

        self.get_logger().info(
            f"[GRIP] width={obj_world_width:.3f}m → "
            f"open={math.degrees(open_angle):.1f}°({open_width*100:.0f}cm) "
            f"close={math.degrees(close_angle):.1f}°({close_width*100:.0f}cm)")
        return open_angle, close_angle

    # =================================================================
    # Scanner (Step 9)
    # =================================================================

    def _enable_scanner(self, on: bool):
        """스캐너 카메라 ON/OFF (3회 전송으로 메시지 유실 방지)"""
        msg = Bool()
        msg.data = on
        for _ in range(3):
            self.scanner_enable_pub.publish(msg)
            time.sleep(0.05)
        self.get_logger().info(f"[SCANNER] {'ON' if on else 'OFF'}")
        if on:
            with self._scanner_lock:
                self._scanner_rgb = None
                self._scanner_depth = None
                self._scanner_rgb_stamp = 0.0
                self._scanner_depth_stamp = 0.0

    def _wait_for_scanner_images(self, timeout=None):
        """Scanner RGB + Depth 둘 다 수신 대기.
        Returns: (rgb_image, depth_image) numpy arrays, or (None, None)
        """
        if timeout is None:
            timeout = self.camera_image_timeout + 1.0  # scanner는 좀 더 대기
        t0 = time.time()
        rgb_img = None
        depth_img = None

        while time.time() - t0 < timeout:
            with self._scanner_lock:
                if self._scanner_rgb is not None and self._scanner_rgb_stamp > t0:
                    np_arr = np.frombuffer(self._scanner_rgb, np.uint8)
                    rgb_img = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
                if self._scanner_depth is not None and self._scanner_depth_stamp > t0:
                    np_arr = np.frombuffer(self._scanner_depth, np.uint8)
                    # 16-bit depth: R=hi, G=lo → BGR에서 B=0, G=lo, R=hi
                    depth_bgr = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
                    if depth_bgr is not None:
                        depth_img = (depth_bgr[:, :, 2].astype(np.uint16) * 256
                                     + depth_bgr[:, :, 1].astype(np.uint16))

            if rgb_img is not None and depth_img is not None:
                return rgb_img, depth_img
            time.sleep(0.1)

        if rgb_img is None:
            self.get_logger().warn("[SCANNER] RGB timeout")
        if depth_img is None:
            self.get_logger().warn("[SCANNER] Depth timeout")
        return rgb_img, depth_img

    def _save_scanner_debug(self, rgb_img, depth_img, result):
        """Scanner 캡처 이미지를 /tmp에 저장 (디버그/확인용)"""
        try:
            cv2.imwrite('/tmp/scanner_rgb.jpg', rgb_img)
            if depth_img is not None:
                depth_8bit = (depth_img / 257).astype(np.uint8)
                cv2.imwrite('/tmp/scanner_depth.png', depth_8bit)
                depth_color = cv2.applyColorMap(depth_8bit, cv2.COLORMAP_JET)
                cv2.imwrite('/tmp/scanner_depth_color.jpg', depth_color)

            debug = rgb_img.copy()

            # item_mask 시각화 (반투명 오버레이)
            if result and result.get('item_mask') is not None:
                mask = result['item_mask']
                cv2.imwrite('/tmp/scanner_item_mask.jpg', mask)
                # 마스크를 빨간색 반투명으로 오버레이
                overlay = debug.copy()
                overlay[mask > 0] = [0, 0, 200]  # 빨간 하이라이트
                debug = cv2.addWeighted(debug, 0.7, overlay, 0.3, 0)

            # 토트 ROI 표시
            roi = result.get('tote_roi') if result else None
            if roi:
                cv2.rectangle(debug, (roi[0], roi[1]), (roi[2], roi[3]),
                              (0, 255, 255), 2)
                cv2.putText(debug, "TOTE ROI", (roi[0], roi[1] - 5),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 255, 255), 1)
                # ROI 모서리에 frac 방향 표시
                cv2.putText(debug, "TL(0,0)", (roi[0]+2, roi[1]+12),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.3, (0, 255, 255), 1)
                cv2.putText(debug, "TR(1,0)", (roi[2]-45, roi[1]+12),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.3, (0, 255, 255), 1)
                cv2.putText(debug, "BL(0,1)", (roi[0]+2, roi[3]-3),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.3, (0, 255, 255), 1)
                cv2.putText(debug, "BR(1,1)", (roi[2]-45, roi[3]-3),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.3, (0, 255, 255), 1)

            if result and result.get('objects'):
                for i, obj in enumerate(result['objects']):
                    x = int(obj['cx'] - obj['w'] / 2)
                    y = int(obj['cy'] - obj['h'] / 2)
                    w, h = int(obj['w']), int(obj['h'])
                    color = (0, 255, 0)
                    cv2.rectangle(debug, (x, y), (x + w, y + h), color, 2)
                    label = (f"#{i} a={obj['area']:.0f} "
                             f"d={obj['depth_m']:.2f}m s={obj['score']:.1f}")
                    cv2.putText(debug, label, (x, y - 5),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.35, color, 1)

                best = result['best']
                bx = int(best['cx'] - best['w'] / 2)
                by = int(best['cy'] - best['h'] / 2)
                cv2.rectangle(debug, (bx, by),
                              (bx + int(best['w']), by + int(best['h'])),
                              (0, 0, 255), 3)
                frac_label = (f"PICK TARGET  frac=({best.get('frac_x',0):.2f},"
                              f"{best.get('frac_y',0):.2f})")
                cv2.putText(debug, frac_label, (bx, by - 15),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 255), 2)
            else:
                cv2.putText(debug, "NO OBJECTS DETECTED", (10, 30),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)

            cv2.imwrite('/tmp/scanner_debug.jpg', debug)
            self.get_logger().info(
                "[SCANNER] Saved: scanner_rgb.jpg, scanner_debug.jpg, "
                "scanner_depth.png, scanner_depth_color.jpg")
        except Exception as e:
            self.get_logger().warn(f"[SCANNER] Image save failed: {e}")

    def _find_tote_roi(self, rgb_img, depth_img):
        """
        스캐너 이미지에서 토트 내부 ROI 검출.

        전략:
        1. Depth Otsu: 배경(먼 거리)과 토트(중간 거리)를 자동 분리
        2. RGB edge: depth 실패 시 에지 contour

        Returns:
            (x1, y1, x2, y2) — 토트 내부 영역 (pixel 좌표)
            or None
        """
        h, w = rgb_img.shape[:2]
        self._depth_resized_cache = None  # 캐시 초기화

        # ── 방법 1: Depth Otsu thresholding ──
        if depth_img is not None:
            depth_resized = cv2.resize(depth_img, (w, h),
                                       interpolation=cv2.INTER_NEAREST)
            self._depth_resized_cache = depth_resized  # 캐시 저장
            # 16-bit → 8-bit (시각화용이 아니라 Otsu용)
            depth_8bit = (depth_resized / 257).astype(np.uint8)

            # 유효 depth만 사용 (0 제외)
            valid_mask = depth_8bit > 0

            # Otsu: 토트 내부(중간 depth)와 배경(높은 depth)을 자동 분리
            # 반전: 가까운 것=높은값 → 토트 내부가 전경이 됨
            depth_inv = 255 - depth_8bit
            depth_inv[~valid_mask] = 0

            otsu_val, fg_mask = cv2.threshold(
                depth_inv, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

            self.get_logger().info(
                f"[SCANNER] Depth Otsu threshold={255 - otsu_val:.0f} "
                f"(inv={otsu_val:.0f}), "
                f"fg_pixels={cv2.countNonZero(fg_mask)}/{h*w}")

            # morphology: 구멍 메우기 + 잡음 제거
            kernel = np.ones((5, 5), np.uint8)
            fg_mask = cv2.morphologyEx(fg_mask, cv2.MORPH_CLOSE, kernel,
                                        iterations=3)
            fg_mask = cv2.morphologyEx(fg_mask, cv2.MORPH_OPEN, kernel,
                                        iterations=1)

            contours, _ = cv2.findContours(fg_mask, cv2.RETR_EXTERNAL,
                                           cv2.CHAIN_APPROX_SIMPLE)
            total_area = h * w
            best_rect = None
            best_area = 0
            for c in contours:
                area = cv2.contourArea(c)
                ratio = area / total_area
                if ratio < 0.05 or ratio > 0.70:
                    continue
                x, y, rw, rh = cv2.boundingRect(c)
                aspect = rw / max(rh, 1)
                if 0.3 < aspect < 3.0 and area > best_area:
                    best_area = area
                    best_rect = (x, y, x + rw, y + rh)

            if best_rect is not None:
                # 디버그: depth ROI 마스크 저장
                try:
                    cv2.imwrite('/tmp/scanner_depth_roi_mask.jpg', fg_mask)
                except Exception:
                    pass
                self.get_logger().info(
                    f"[SCANNER] Tote ROI (depth-otsu): {best_rect}")
                return best_rect
            else:
                self.get_logger().info(
                    "[SCANNER] Depth Otsu: no valid rect found")

        # ── 방법 2: RGB edge 기반 (fallback) ──
        mx = int(w * 0.18)
        my_top = int(h * 0.02)
        my_bot = int(h * 0.30)
        center_rgb = rgb_img[my_top:h - my_bot, mx:w - mx]

        gray = cv2.cvtColor(center_rgb, cv2.COLOR_BGR2GRAY)
        edges = cv2.Canny(gray, 50, 150)
        edges = cv2.dilate(edges, np.ones((3, 3), np.uint8), iterations=2)
        edges = cv2.morphologyEx(edges, cv2.MORPH_CLOSE,
                                  np.ones((7, 7), np.uint8))

        contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL,
                                       cv2.CHAIN_APPROX_SIMPLE)
        ch, cw = center_rgb.shape[:2]
        center_area = ch * cw

        best_rect = None
        best_area = 0
        for c in contours:
            area = cv2.contourArea(c)
            ratio = area / center_area
            if ratio < 0.05 or ratio > 0.80:
                continue
            x, y, rw, rh = cv2.boundingRect(c)
            aspect = rw / max(rh, 1)
            if 0.3 < aspect < 3.0 and area > best_area:
                best_area = area
                best_rect = (x + mx, y + my_top,
                             x + rw + mx, y + rh + my_top)

        if best_rect is not None:
            self.get_logger().info(f"[SCANNER] Tote ROI (edge): {best_rect}")
            return best_rect

        return None

    def _analyze_scanner_data(self, rgb_img, depth_img):
        """
        Scanner RGB + Depth 분석 (토트/아이템 색상 무관).

        역할:
        - Depth: (1) 토트 ROI 정밀 검출, (2) 토트 바닥 vs 아이템 높이 분리
        - RGB:   depth 실패 시 보조 (토트 바닥색과 다른 영역 = 아이템)

        Returns:
            dict with 'objects', 'best', 'pick_height', 'tote_roi', 'item_mask'
            or None
        """
        if rgb_img is None:
            return None

        rgb_h, rgb_w = rgb_img.shape[:2]
        kernel_small = np.ones((3, 3), np.uint8)

        # ── Step 1: 토트 ROI 검출 ──
        tote_roi = self._find_tote_roi(rgb_img, depth_img)

        if tote_roi is None:
            mx = int(rgb_w * 0.20)
            my = int(rgb_h * 0.15)
            tote_roi = (mx, my, rgb_w - mx, rgb_h - my)
            self.get_logger().info(
                f"[SCANNER] Tote ROI fallback (center): {tote_roi}")

        rx1, ry1, rx2, ry2 = tote_roi
        # 토트 벽/프레임 제외: ROI 크기의 12% 축소
        shrink_x = max(int((rx2 - rx1) * 0.12), 5)
        shrink_y = max(int((ry2 - ry1) * 0.12), 5)
        rx1 = min(rx1 + shrink_x, rx2)
        ry1 = min(ry1 + shrink_y, ry2)
        rx2 = max(rx2 - shrink_x, rx1)
        ry2 = max(ry2 - shrink_y, ry1)

        roi_rgb = rgb_img[ry1:ry2, rx1:rx2]
        if roi_rgb.size == 0:
            self.get_logger().warn("[SCANNER] ROI is empty")
            return None

        roi_h, roi_w = roi_rgb.shape[:2]
        roi_area = roi_h * roi_w

        self.get_logger().info(
            f"[SCANNER] ROI after shrink: ({rx1},{ry1})-({rx2},{ry2}) "
            f"size={roi_w}x{roi_h}")

        # ── Step 2: Depth 기반 아이템 검출 ──
        depth_item_mask = np.zeros((roi_h, roi_w), dtype=np.uint8)
        # _find_tote_roi에서 이미 resize한 캐시 재사용
        depth_resized = getattr(self, '_depth_resized_cache', None)
        if depth_resized is None and depth_img is not None:
            depth_resized = cv2.resize(depth_img, (rgb_w, rgb_h),
                                       interpolation=cv2.INTER_NEAREST)
        tote_floor_depth = 0.0

        if depth_resized is not None:
            roi_depth = depth_resized[ry1:ry2, rx1:rx2]

            if roi_depth.size > 0:
                valid_depths = roi_depth[roi_depth > 0].flatten()
                if len(valid_depths) > 100:
                    # 토트 바닥 = ROI 내에서 가장 많은 depth 값 (히스토그램 피크)
                    hist, bin_edges = np.histogram(valid_depths, bins=50)
                    peak_bin = np.argmax(hist)
                    tote_floor_depth = float(
                        (bin_edges[peak_bin] + bin_edges[peak_bin + 1]) / 2.0)
                    tote_floor_depth_m = (
                        tote_floor_depth / 65535.0 * self.scanner_max_depth)

                    # 아이템 = 바닥보다 가까운(depth 값 더 작은) 영역
                    # 최소 차이: 2cm 또는 바닥 depth의 3%
                    min_diff_val = max(
                        tote_floor_depth * 0.03,
                        0.02 / self.scanner_max_depth * 65535)
                    depth_item_mask[
                        (roi_depth > 0) &
                        (roi_depth < tote_floor_depth - min_diff_val)] = 255

                    depth_item_mask = cv2.morphologyEx(
                        depth_item_mask, cv2.MORPH_OPEN, kernel_small)
                    depth_item_mask = cv2.morphologyEx(
                        depth_item_mask, cv2.MORPH_CLOSE, kernel_small,
                        iterations=2)

                    depth_item_px = cv2.countNonZero(depth_item_mask)
                    self.get_logger().info(
                        f"[SCANNER] Depth: floor={tote_floor_depth:.0f} "
                        f"({tote_floor_depth_m:.3f}m) "
                        f"min_diff={min_diff_val:.0f} "
                        f"item_pixels={depth_item_px}/{roi_area}")

        # ── Step 3: RGB 기반 아이템 검출 (보조) ──
        rgb_item_mask = np.zeros((roi_h, roi_w), dtype=np.uint8)
        roi_hsv = cv2.cvtColor(roi_rgb, cv2.COLOR_BGR2HSV)

        # Dominant color: depth로 바닥 영역 특정 후 그 색상 추출
        if depth_resized is not None and tote_floor_depth > 0:
            roi_depth_local = depth_resized[ry1:ry2, rx1:rx2]
            floor_band = max(tote_floor_depth * 0.03,
                             0.01 / self.scanner_max_depth * 65535)
            floor_mask = (
                (roi_depth_local > tote_floor_depth - floor_band) &
                (roi_depth_local < tote_floor_depth + floor_band))
            floor_px_hsv = roi_hsv[floor_mask]
            floor_px_bgr = roi_rgb[floor_mask]
        else:
            floor_px_hsv = np.array([])
            floor_px_bgr = np.array([])

        if len(floor_px_hsv) > 50:
            dominant_hsv = np.median(floor_px_hsv, axis=0)
            dominant_bgr = np.median(floor_px_bgr, axis=0)
            self.get_logger().info(
                f"[SCANNER] Floor color (depth) BGR: "
                f"({dominant_bgr[0]:.0f},{dominant_bgr[1]:.0f},"
                f"{dominant_bgr[2]:.0f})")
        else:
            # Fallback: ROI 전체 median (면적 최대 = 바닥)
            dominant_bgr = np.median(
                roi_rgb.reshape(-1, 3), axis=0).astype(np.float32)
            dominant_hsv = np.median(
                roi_hsv.reshape(-1, 3), axis=0).astype(np.float32)
            self.get_logger().info(
                f"[SCANNER] Floor color (median) BGR: "
                f"({dominant_bgr[0]:.0f},{dominant_bgr[1]:.0f},"
                f"{dominant_bgr[2]:.0f})")

        # HSV + BGR 거리
        h_diff = np.minimum(
            np.abs(roi_hsv[:, :, 0].astype(np.float32) - dominant_hsv[0]),
            180 - np.abs(
                roi_hsv[:, :, 0].astype(np.float32) - dominant_hsv[0]))
        s_diff = np.abs(
            roi_hsv[:, :, 1].astype(np.float32) - dominant_hsv[1])
        v_diff = np.abs(
            roi_hsv[:, :, 2].astype(np.float32) - dominant_hsv[2])
        hsv_dist = h_diff * 2.0 + s_diff * 0.5 + v_diff * 0.5
        bgr_diff = np.linalg.norm(
            roi_rgb.astype(np.float32) - dominant_bgr.astype(np.float32),
            axis=2)

        rgb_item_mask[(hsv_dist > 25) | (bgr_diff > 40)] = 255
        rgb_item_mask = cv2.morphologyEx(
            rgb_item_mask, cv2.MORPH_OPEN, kernel_small)
        rgb_item_mask = cv2.morphologyEx(
            rgb_item_mask, cv2.MORPH_CLOSE, kernel_small)

        rgb_item_px = cv2.countNonZero(rgb_item_mask)
        self.get_logger().info(
            f"[SCANNER] RGB item_pixels={rgb_item_px}/{roi_area} "
            f"({rgb_item_px/max(roi_area,1)*100:.0f}%)")

        # ── Step 4: Depth + RGB 결합 ──
        depth_pct = cv2.countNonZero(depth_item_mask) / max(roi_area, 1)
        rgb_pct = rgb_item_px / max(roi_area, 1)

        depth_ok = depth_pct > 0.01
        # RGB가 ROI의 80% 이상이면 실패 (전부 아이템일 수 없음)
        rgb_ok = 0.01 < rgb_pct < 0.80

        if depth_ok and rgb_ok:
            # 교집합: depth가 "가까운" 곳이면서 RGB도 "다른 색"인 곳
            item_mask = cv2.bitwise_and(depth_item_mask, rgb_item_mask)
            # 교집합이 너무 작으면 depth만 사용
            if cv2.countNonZero(item_mask) < roi_area * 0.005:
                item_mask = depth_item_mask
                method = "depth_only(and_too_small)"
            else:
                method = "depth_AND_rgb"
        elif depth_ok:
            item_mask = depth_item_mask
            method = "depth_only"
        elif rgb_ok:
            item_mask = rgb_item_mask
            method = "rgb_only"
        else:
            # 둘 다 실패 → Laplacian 텍스처 감지
            self.get_logger().info(
                "[SCANNER] Depth+RGB both failed, trying texture")
            gray_roi = cv2.cvtColor(roi_rgb, cv2.COLOR_BGR2GRAY)
            lap = cv2.Laplacian(gray_roi, cv2.CV_64F)
            lap_abs = np.abs(lap).astype(np.uint8)
            _, item_mask = cv2.threshold(
                lap_abs, 15, 255, cv2.THRESH_BINARY)
            item_mask = cv2.morphologyEx(
                item_mask, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
            item_mask = cv2.morphologyEx(
                item_mask, cv2.MORPH_OPEN, kernel_small)
            method = "texture"

        # ── Step 5: 큰 blob 분리 (distance transform) ──
        contours, _ = cv2.findContours(
            item_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        large_blobs = [c for c in contours
                       if cv2.contourArea(c) > roi_area * 0.35]
        if large_blobs:
            self.get_logger().info(
                f"[SCANNER] Large blob ({len(large_blobs)}), splitting")
            dist = cv2.distanceTransform(item_mask, cv2.DIST_L2, 5)
            if dist.max() > 0:
                _, thresh = cv2.threshold(
                    dist, 0.35 * dist.max(), 255, 0)
                thresh = thresh.astype(np.uint8)
                split_contours, _ = cv2.findContours(
                    thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                if len(split_contours) > len(contours):
                    contours = split_contours
                    method += "+split"

        # ── 면적 + 가장자리 마진 필터 ──
        # ROI 가장자리 10% 안에 중심이 있는 contour = 토트 벽/그림자
        min_area = 150
        max_area = roi_area * 0.45
        margin_x = roi_w * 0.10
        margin_y = roi_h * 0.10
        valid_contours = []
        for c in contours:
            area = cv2.contourArea(c)
            if area < min_area or area > max_area:
                continue
            x, y, bw, bh = cv2.boundingRect(c)
            cx = x + bw / 2.0
            cy = y + bh / 2.0
            if cx < margin_x or cx > roi_w - margin_x:
                continue
            if cy < margin_y or cy > roi_h - margin_y:
                continue
            valid_contours.append(c)
        self.get_logger().info(
            f"[SCANNER] method={method} "
            f"candidates={len(valid_contours)}/{len(contours)} "
            f"(area {min_area}~{max_area:.0f}, margin=10%)")

        # 디버그용 full_mask
        full_mask = np.zeros((rgb_h, rgb_w), dtype=np.uint8)
        full_mask[ry1:ry2, rx1:rx2] = item_mask

        if not valid_contours:
            areas = [int(cv2.contourArea(c)) for c in contours[:8]]
            self.get_logger().warn(
                f"[SCANNER] No valid objects "
                f"(contours={len(contours)} areas={areas})")
            return {'objects': [], 'best': None, 'pick_height': 0,
                    'tote_roi': (rx1, ry1, rx2, ry2),
                    'item_mask': full_mask}

        # ── Step 6: 각 물체 분석 ──
        objects = []
        for contour in valid_contours:
            area = cv2.contourArea(contour)
            x, y, bw, bh = cv2.boundingRect(contour)
            cx = x + bw / 2.0
            cy = y + bh / 2.0

            # depth 높이 추정
            depth_m = 0.0
            height_above_tote = 0.05
            if depth_resized is not None:
                obj_mask_full = np.zeros((rgb_h, rgb_w), dtype=np.uint8)
                shifted = contour.copy()
                shifted[:, :, 0] += rx1
                shifted[:, :, 1] += ry1
                cv2.drawContours(obj_mask_full, [shifted], -1, 255, -1)
                obj_depths = depth_resized[obj_mask_full > 0]

                valid_od = obj_depths[obj_depths > 0]
                if len(valid_od) > 0:
                    closest = float(np.percentile(valid_od, 25))
                    depth_m = closest / 65535.0 * self.scanner_max_depth
                    height_above_tote = max(
                        self.scanner_h_above_tote - depth_m, 0.0)

            # 스코어
            top_score = 1.0 - (cy / max(roi_h, 1))
            height_score = min(height_above_tote / 0.20, 1.0)
            size_ratio = area / roi_area
            area_penalty = max(0.0, (size_ratio / 0.10) - 1.0) * 0.3
            score = height_score * 2.0 + top_score * 1.0 - area_penalty

            frac_x = cx / max(roi_w, 1)
            frac_y = cy / max(roi_h, 1)

            obj_info = {
                'cx': cx + rx1, 'cy': cy + ry1,
                'w': bw, 'h': bh, 'area': area,
                'depth_m': depth_m,
                'height_above_tote': height_above_tote,
                'score': score,
                'frac_x': frac_x, 'frac_y': frac_y,
            }
            objects.append(obj_info)
            self.get_logger().info(
                f"[SCANNER] Obj: ({obj_info['cx']:.0f},{obj_info['cy']:.0f}) "
                f"{bw}x{bh} a={area:.0f} "
                f"d={depth_m:.3f}m h={height_above_tote:.3f}m "
                f"s={score:.2f}")

        if not objects:
            return {'objects': [], 'best': None, 'pick_height': 0,
                    'tote_roi': (rx1, ry1, rx2, ry2),
                    'item_mask': full_mask}

        best_idx = max(range(len(objects)), key=lambda i: objects[i]['score'])
        best = objects[best_idx]
        pick_height = max(best['height_above_tote'] + 0.02, 0.05)

        self.get_logger().info(
            f"[SCANNER] ★ Best: #{best_idx} ({best['cx']:.0f},{best['cy']:.0f}) "
            f"frac=({best['frac_x']:.2f},{best['frac_y']:.2f}) "
            f"d={best['depth_m']:.3f}m → pick_h={pick_height:.3f}m")

        return {
            'objects': objects,
            'best': best,
            'best_idx': best_idx,
            'pick_height': pick_height,
            'tote_roi': (rx1, ry1, rx2, ry2),
            'item_mask': full_mask,
            '_depth_detected_items': depth_ok,
        }

    # =================================================================
    # VLA Control (기존 유지)
    # =================================================================

    def _enable_vla(self):
        msg = String()
        msg.data = 'start'
        self.vla_enable_pub.publish(msg)
        self.vla_active = True
        self.get_logger().info("[VLA] Inference ENABLED")

    def _disable_vla(self):
        msg = String()
        msg.data = 'stop'
        self.vla_enable_pub.publish(msg)
        self.vla_active = False
        self.get_logger().info("[VLA] Inference DISABLED")

    def _wait_vla_complete(self, timeout=None):
        if timeout is None:
            timeout = self.vla_timeout
        t0 = time.time()
        while rclpy.ok() and time.time() - t0 < timeout:
            time.sleep(0.2)
        self.get_logger().info(f"[VLA] Session ended ({time.time()-t0:.1f}s)")

    # =================================================================
    # Task Execution
    # =================================================================

    def _start_task(self, action: ActionType):
        thread = threading.Thread(
            target=self._run_sequence, args=(action,), daemon=True)
        thread.start()

    def _run_sequence(self, action: ActionType):
        """메인 시퀀스: Step 5 ~ 12"""
        try:
            # ★ 피드백 대기: initial_synced 될 때까지 최대 10초 대기
            t0 = time.time()
            while not self._initial_synced and time.time() - t0 < 10.0:
                time.sleep(0.1)
            if not self._initial_synced:
                self.get_logger().warn("[SEQ] 10초간 joint feedback 미수신, 강제 시작")
                self._initial_synced = True

            # ★ 작업 시작 전: commanded를 현재 물리 위치로 동기화
            #   _initial_synced=True로 설정해서 _joint_state_cb가 target을 덮어쓰지 않도록
            with self.task_lock:
                self.commanded_joints = self.current_joints.copy()
                self.target_joints = self.current_joints.copy()
            self.get_logger().info(
                f"[SEQ] Task start sync: commanded = current_joints "
                f"(synced={len(self._received_joint_set)} joints)")
            self._publish_status(f"started:{action.name.lower()}")

            # 진단: 매핑 상태 출력
            received = sorted(self._received_joint_set)
            missing = sorted(set(SEQ_JOINT_NAMES) - self._received_joint_set)
            self.get_logger().info(
                f"[SEQ] Joint feedback: {len(received)}/{NUM_JOINTS} "
                f"({', '.join(received)})")
            if missing:
                self.get_logger().warn(
                    f"[SEQ] !! NO feedback: {', '.join(missing)} "
                    f"→ 이 관절들 Inspector에서 매핑했는지 확인!")

            # 티어 높이 계산 — slot_targets 직접 사용 (캘리브레이션 값)
            tier_y = (self.tier_heights[self.target_tier]
                      if self.target_tier < len(self.tier_heights) else 0.0)
            if self.target_tier < len(self.slot_targets):
                slot_target = self.slot_targets[self.target_tier]
            else:
                slot_target = max(0.0, tier_y - self.slot_offset)
            self._tier_slot_target = slot_target  # pick 후 토트 복귀 시 사용

            self.get_logger().info(
                f"[SEQ] ═══ Start {action.name} "
                f"(tier={self.target_tier}, tierY={tier_y:.3f}, slot={slot_target:.3f}) ═══")

            # ── DROPOFF: 리프트 없이 적재 물체만 해제+삭제 ──
            if action == ActionType.DROPOFF:
                self._set_state(TaskState.RELEASE_TOTE)
                self._send_tote_grip('release_caught')
                time.sleep(1.0)

                self._set_state(TaskState.COMPLETE)
                self._publish_status('complete:dropoff')
                self._task_result_success = True
                self._task_result_msg = 'complete:dropoff'
                return

            # ── Step 5: 슬롯 + 팔 같이 리프트 (같은 높이로 동시 이동) ──
            self._set_state(TaskState.LIFT_TO_TIER)
            self._set_target(slot_carriage=slot_target, arm_carriage=slot_target)
            self._wait_for_arrival(timeout=20.0)

            # ── Step 7: 슬라이드 확장 ──
            self._set_state(TaskState.EXTEND_SLIDE)
            self._set_target(tote_slide_left=self.slide_ext)
            self._wait_for_arrival(timeout=self.slide_timeout)

            # ── Step 7b: 토트 그립 (슬라이드 안정화 후) ──
            self._set_state(TaskState.GRIP_TOTE)
            time.sleep(0.5)  # 슬라이드 물리 안정화 대기
            self._send_tote_grip('grip')
            time.sleep(1.5)  # 흡입/그립 동작 완료 대기

            # ── Step 8: 슬라이드 복귀 ──
            self._set_state(TaskState.RETRACT_SLIDE)
            self._set_target(tote_slide_left=0.0)
            self._wait_for_arrival(timeout=self.slide_timeout)

            # ── Step 9-11: Pick ──
            # 우선순위: VLA → Unity 쿼리 (메인) → 카메라 (대안) → Rule-based
            if action == ActionType.PICKUP:
                if self.use_vla:
                    self._set_state(TaskState.VLA_PICK)
                    self._enable_vla()
                    self._wait_vla_complete()
                    self._disable_vla()
                    with self.task_lock:
                        self.target_joints = self.current_joints.copy()
                        self.commanded_joints = self.current_joints.copy()
                else:
                    # 메인: Unity 쿼리 기반 (arm pivot 기준 정확한 좌표)
                    self._unity_guided_pick()

            # ── Place: 물체를 opened box에 놓기 ──
            if action == ActionType.PICKUP:
                self._set_state(TaskState.PLACE)

                # 1. place 위치 선택 (분산 순환)
                if self.place_positions:
                    p_yaw, p_elbow = self.place_positions[self._place_index % len(self.place_positions)]
                    self._place_index += 1
                else:
                    p_yaw, p_elbow = self.place_yaw, self.place_elbow
                self.get_logger().info(
                    f"[PLACE] 위치 #{self._place_index}: "
                    f"yaw={math.degrees(p_yaw):.1f}° elbow={math.degrees(p_elbow):.1f}°")

                # 2. place 높이 + 방향 한번에 이동
                # pick_h 기준 + place_height_offset
                place_arm_h = getattr(self, '_last_pick_h', self.place_carriage_h) + self.place_height_offset
                self.get_logger().info(
                    f"[PLACE] 동적높이: pick_h={getattr(self, '_last_pick_h', 'N/A')} "
                    f"→ place_arm={place_arm_h:.3f}")
                self._set_target(
                    arm_carriage=place_arm_h,
                    arm_yaw=p_yaw,
                    arm_elbow=p_elbow,
                    wrist_roll=self.place_roll)
                self._wait_for_arrival(timeout=15.0)
                time.sleep(0.3)

                # 3. 접착 해제
                self._send_tote_grip('release_item')
                time.sleep(0.3)

                # 4. 그리퍼 열기
                place_open = self.grip_open  # 항상 최대(60°)로 열어서 확실히 놓기
                self._set_target(
                    gripper_right=place_open,
                    gripper_left=-place_open,
                    gripper_right2=-place_open,
                    gripper_left2=place_open)
                time.sleep(1.0)

                # 5. 그리퍼↔아이템 충돌 무시 (끼임 방지, 팔 복귀 전에 호출)
                self._send_tote_grip('clear_gripper')
                time.sleep(0.3)

                self.get_logger().info("[SEQ] ═══ Place Complete ═══")

            # ── Step 12: Arm home (팔 접기, 높이는 유지) ──
            self._set_state(TaskState.ARM_HOME)
            self._set_target(
                arm_yaw=0.0, arm_elbow=0.0, wrist_roll=0.0,
                gripper_right=0.0, gripper_left=0.0,
                gripper_right2=0.0, gripper_left2=0.0)
            self._wait_for_arrival(timeout=15.0)

            # ── 토트 반납 ──
            # 순서: 슬라이드 확장(토트를 선반쪽 밀기) → 부착 해제 → 슬라이드 복귀
            # ★ 부착 해제를 먼저 해야 슬라이드 복귀 시 토트가 따라오지 않음
            self._set_state(TaskState.PUSH_TOTE_BACK)
            self._set_target(tote_slide_left=self.slide_ext)
            self._wait_for_arrival(timeout=15.0)
            time.sleep(0.5)  # 슬라이드 물리 안정화

            # 토트를 원래 선반 위치로 복귀 (Idle 상태 → 재사용 가능)
            # release: 현재 위치에 Placed 상태로 남김 (아이템 계속 보임)
            # return: 원래 선반으로 순간이동 + Idle 복귀 + 아이템 숨김
            self._set_state(TaskState.RELEASE_TOTE)
            self._send_tote_grip('return')
            time.sleep(1.0)

            # 슬라이드 복귀
            self._set_target(tote_slide_left=0.0)
            self._wait_for_arrival(timeout=15.0)

            # ── 홈 복귀 ──
            self._set_state(TaskState.RETURN_HOME)
            self._set_all_targets(HOME_POSITION)
            self._wait_for_arrival(timeout=20.0)

            # ── 홈 복귀 완료 후: 놓인 물체를 로봇 자식으로 편입 (이동 시 이탈 방지) ──
            if action == ActionType.PICKUP:
                self._send_tote_grip('catch_placed')
                time.sleep(0.5)

            self._set_state(TaskState.COMPLETE)
            self._publish_status(f"complete:{action.name.lower()}")
            self._task_result_success = True
            self._task_result_msg = f'complete:{action.name.lower()}'

        except Exception as e:
            self._set_state(TaskState.ERROR)
            self._publish_status(f"error:{str(e)}")
            self._task_result_success = False
            self._task_result_msg = str(e)
            import traceback
            self.get_logger().error(f"[SEQ] Error: {e}\n{traceback.format_exc()}")
        finally:
            self._enable_camera(False)  # 카메라 안전 OFF
            self.vla_active = False
            self.state = TaskState.IDLE
            self._task_done_event.set()  # 서비스 응답 대기 해제

    # =================================================================
    # Camera-Guided Pick (신규)
    # =================================================================

    def _camera_guided_pick(self):
        """
        스캐너 카메라 + SCARA IK 기반 픽킹.

        흐름:
        1. 스캐너 관절 전개 → 스캐너 카메라 ON → 촬영 → OFF → 관절 복귀
        2. 이미지에서 물체 감지 (RGB + Depth)
        3. 스캐너 시야 기준 물체 위치 → arm 피벗 기준 IK 좌표 변환
        4. IK → approach → lower → grip → lift
        """
        self.get_logger().info("[SEQ] ═══ Scanner-Guided Pick ═══")

        # 1. 스캐너 관절 전개 (토트 내부를 내려다보는 위치)
        self._set_state(TaskState.CAMERA_DETECT)
        self._set_target(
            scanner_yaw=self.scanner_yaw_rad,
            scanner_arm2=self.scanner_arm2_rad)
        self._wait_for_arrival(timeout=10.0)

        # 2. 스캐너 카메라 ON + 촬영
        self._enable_scanner(True)
        time.sleep(1.0)  # 카메라 안정화 (스캐너는 좀 더 대기)

        rgb_img, depth_img = self._wait_for_scanner_images(timeout=5.0)

        # /tmp에 항상 저장 (디버그용)
        if rgb_img is not None:
            try:
                cv2.imwrite('/tmp/scanner_pick_rgb.jpg', rgb_img)
                self.get_logger().info("[SCANNER] Saved: /tmp/scanner_pick_rgb.jpg")
            except Exception as e:
                self.get_logger().warn(f"[SCANNER] Save failed: {e}")
        if depth_img is not None:
            try:
                depth_8bit = (depth_img / 257).astype(np.uint8)
                cv2.imwrite('/tmp/scanner_pick_depth.png', depth_8bit)
                depth_color = cv2.applyColorMap(depth_8bit, cv2.COLORMAP_JET)
                cv2.imwrite('/tmp/scanner_pick_depth_color.jpg', depth_color)
                self.get_logger().info("[SCANNER] Saved: /tmp/scanner_pick_depth*.jpg")
            except Exception as e:
                self.get_logger().warn(f"[SCANNER] Save failed: {e}")

        # 3. 스캐너 카메라 OFF + 관절 복귀
        self._enable_scanner(False)
        self._set_target(scanner_yaw=0.0, scanner_arm2=0.0)
        self._wait_for_arrival(timeout=10.0)

        # 4. 물체 감지 (depth 없어도 RGB만으로 시도)
        scan_result = None
        if rgb_img is not None:
            scan_result = self._analyze_scanner_data(rgb_img, depth_img)

        # 디버그 이미지 항상 저장 (감지 실패해도)
        if rgb_img is not None:
            self._save_scanner_debug(rgb_img, depth_img, scan_result)

        if scan_result is None or scan_result.get('best') is None:
            self.get_logger().warn("[SEQ] Scanner detection failed, trying Unity query...")

            # Fallback: Unity에서 직접 물체 위치 받아오기
            unity_objects = self._query_tote_objects(timeout=3.0)
            if unity_objects and len(unity_objects) > 0:
                best_obj = max(unity_objects, key=lambda o: o.get('y', 0))
                self.get_logger().info(
                    f"[PICK] ★ Unity fallback → {best_obj['name']} "
                    f"pos=({best_obj['x']:.3f},{best_obj['y']:.3f},{best_obj['z']:.3f})")

                target_x = best_obj['x']
                target_z = best_obj['z']
                D = math.sqrt(target_x**2 + target_z**2)

                if D > self.effective_reach:
                    scale = (self.effective_reach - 0.01) / D
                    target_x *= scale
                    target_z *= scale
                elif D < self.effective_min_reach:
                    scale = (self.effective_min_reach + 0.01) / D
                    target_x *= scale
                    target_z *= scale
                    self.get_logger().warn(
                        f"[IK] 너무 가까움 D={D:.3f} < min={self.effective_min_reach:.3f}")

                yaw, elbow = self._solve_scara_ik(target_x, target_z)
                yaw = max(-self.yaw_limit, min(self.yaw_limit, yaw))
                elbow = max(-self.elbow_limit, min(self.elbow_limit, elbow))
                wrist_roll = 0.0

                pick_h = max(best_obj.get('y', self.pick_carriage_h), 0.05)
                obj_w = best_obj.get('width', 0.08)
                open_angle, close_angle = self._compute_gripper_angles(obj_w)
            else:
                self.get_logger().warn(
                    "[PICK] ★★ 모든 감지 실패 → 토트 중앙 파지 (기본값)")
                yaw = math.radians(20.0)
                elbow = math.radians(-65.0)
                wrist_roll = 0.0
                pick_h = self.pick_carriage_h
                open_angle = self.grip_open
                close_angle = self.grip_close
        else:
            best = scan_result['best']
            n_objects = len(scan_result.get('objects', []))
            img_h, img_w = rgb_img.shape[:2]

            self.get_logger().info(
                f"[PICK] ★ 스캐너 감지 성공: {n_objects}개 물체 중 "
                f"#{scan_result.get('best_idx', '?')} 선택 "
                f"(score={best.get('score',0):.1f}, "
                f"area={best.get('area',0)}, "
                f"pos=({best.get('cx',0):.0f},{best.get('cy',0):.0f}))")

            depth_measured_h = best.get('height_above_tote', 0.0)
            depth_reliable = (scan_result.get('_depth_detected_items', False)
                              and depth_measured_h > 0.02)

            if depth_reliable:
                pick_h = (self.pick_carriage_h
                          + depth_measured_h - self.pick_height_offset)
            else:
                pick_h = self.pick_carriage_h

            pick_h = max(pick_h, self.pick_carriage_h - 0.05)
            pick_h = min(pick_h, self.approach_h - 0.1)

            self.get_logger().info(
                f"[PICK] Height: depth_h={depth_measured_h:.3f}m "
                f"reliable={depth_reliable} → arm_carriage={pick_h:.3f}")

            # ── FK+IK 보간 (모서리 각도→물리좌표 보간→IK 역산) ──
            # 직접 각도 보간은 SCARA FK의 비선형성(sin/cos) 때문에
            # 중간 위치에서 실제 물리 좌표와 큰 오차 발생.
            # FK로 물리좌표 구한 뒤 보간하고 IK로 역산하면 정확.
            frac_x = best.get('frac_x', 0.5)
            frac_y = best.get('frac_y', 0.5)
            fx, fy = frac_x, frac_y

            # 1) 네 모서리 FK: 캘리브레이션 각도 → 물리 좌표
            corners = [self.corner_tl, self.corner_tr,
                       self.corner_bl, self.corner_br]
            fk_positions = []
            for i, (yd, ed, rd) in enumerate(corners):
                px, pz = self._scara_fk(math.radians(yd), math.radians(ed))
                fk_positions.append((px, pz))
                labels = ['TL', 'TR', 'BL', 'BR']
                self.get_logger().info(
                    f"[FK] {labels[i]}: yaw={yd:.1f}° elbow={ed:.1f}° "
                    f"→ pos=({px:.3f}, {pz:.3f})")

            # 2) 물리 좌표 이중선형보간
            target_x = ((1-fx)*(1-fy) * fk_positions[0][0] +
                        fx*(1-fy)     * fk_positions[1][0] +
                        (1-fx)*fy     * fk_positions[2][0] +
                        fx*fy         * fk_positions[3][0])
            target_z = ((1-fx)*(1-fy) * fk_positions[0][1] +
                        fx*(1-fy)     * fk_positions[1][1] +
                        (1-fx)*fy     * fk_positions[2][1] +
                        fx*fy         * fk_positions[3][1])

            self.get_logger().info(
                f"[PICK] frac=({frac_x:.2f},{frac_y:.2f}) "
                f"→ FK interp pos=({target_x:.3f}, {target_z:.3f})")

            # 3) IK 역산 → 정확한 관절 각도
            yaw, elbow = self._solve_scara_ik(target_x, target_z)

            # 4) Roll은 선형보간 (FK 무관)
            roll_deg = ((1-fx)*(1-fy) * corners[0][2] +
                        fx*(1-fy)     * corners[1][2] +
                        (1-fx)*fy     * corners[2][2] +
                        fx*fy         * corners[3][2])
            wrist_roll = math.radians(roll_deg)

            self.get_logger().info(
                f"[PICK] FK+IK result: yaw={math.degrees(yaw):.1f}° "
                f"elbow={math.degrees(elbow):.1f}° roll={roll_deg:.1f}°")

            yaw = max(-self.yaw_limit, min(self.yaw_limit, yaw))
            elbow = max(-self.elbow_limit, min(self.elbow_limit, elbow))

            scanner_height = self.scanner_h_above_tote
            obj_width = self._estimate_object_width(
                best['w'], img_w, scanner_height, img_h)
            open_angle, close_angle = self._compute_gripper_angles(obj_width)

        # place에서 사용할 수 있도록 저장
        self._last_open_angle = open_angle

        self.get_logger().info(
            f"[PICK] Final: yaw={math.degrees(yaw):.1f}° elbow={math.degrees(elbow):.1f}° "
            f"roll={math.degrees(wrist_roll):.1f}° "
            f"pick_h={pick_h:.3f}m grip_open={math.degrees(open_angle):.1f}°")

        # wrist_roll 진단
        wr_has_fb = 'wrist_roll' in self._received_joint_set
        wr_cur = self.current_joints[WRIST_ROLL]
        self.get_logger().info(
            f"[PICK] wrist_roll 진단: target={math.degrees(wrist_roll):.1f}° "
            f"current={math.degrees(wr_cur):.1f}° feedback={'OK' if wr_has_fb else 'NO_FB!'}")

        # 5. 접근 (approach height에서 IK 위치로)
        self._set_state(TaskState.IK_APPROACH)
        # approach: pick_h보다 0.3m 위 (물체 바로 위에서 접근)
        approach_for_pick = self.approach_h
        self._set_target(
            arm_yaw=yaw,
            arm_elbow=elbow,
            wrist_roll=wrist_roll,
            arm_carriage=approach_for_pick,
            gripper_right=open_angle,
            gripper_left=-open_angle,
            gripper_right2=-open_angle,
            gripper_left2=open_angle)
        self._wait_for_arrival(timeout=10.0)

        # 도착 후 실제 관절 상태 확인
        self.get_logger().info(
            f"[PICK] Arrived: yaw={math.degrees(self.current_joints[ARM_YAW]):.1f}° "
            f"elbow={math.degrees(self.current_joints[ARM_ELBOW]):.1f}° "
            f"roll={math.degrees(self.current_joints[WRIST_ROLL]):.1f}° "
            f"carriage={self.current_joints[ARM_CARRIAGE]:.3f}")

        # 6. 하강
        self._set_state(TaskState.LOWER_TO_PICK)
        self._set_target(arm_carriage=pick_h)
        self._wait_for_arrival(timeout=10.0)
        time.sleep(0.3)

        # 7. 그리퍼 닫기
        self._set_state(TaskState.GRIP_OBJECT)
        self._set_target(
            gripper_right=close_angle,
            gripper_left=-close_angle,
            gripper_right2=-close_angle,
            gripper_left2=close_angle)
        time.sleep(1.0)

        # 8. 리프트 (pick 위치에서 0.3m 위로)
        self._set_state(TaskState.LIFT_OBJECT)
        self._set_target(arm_carriage=approach_for_pick)
        self._wait_for_arrival(timeout=10.0)

        self.get_logger().info("[SEQ] ═══ Scanner-Guided Pick Complete ═══")

    # =================================================================
    # Unity Query-based Pick (메인 픽 방법)
    # =================================================================

    def _unity_guided_pick(self):
        """
        Unity에서 토트 내 물체 위치를 직접 받아 IK로 접근.
        arm pivot 기준 상대좌표(x, y, z)와 물체 크기(width)를 사용.
        """
        self.get_logger().info("[SEQ] ═══ Unity Query-Guided Pick ═══")
        self._set_state(TaskState.CAMERA_DETECT)

        # 1. Unity에 물체 위치 쿼리
        objects = self._query_tote_objects(timeout=5.0)

        if not objects or len(objects) == 0:
            self.get_logger().warn(
                "[PICK] Unity 쿼리 실패 — 토트 중앙 기본 파지")
            yaw = math.radians(20.0)
            elbow = math.radians(-65.0)
            wrist_roll = 0.0
            pick_h = self.pick_carriage_h
            open_angle = self.grip_open
            close_angle = self.grip_close
            target_x, target_z = self._scara_fk(yaw, elbow)
        else:
            # 2. 모든 물체 로그 + 가장 높은(y가 큰) 물체 선택
            for obj in objects:
                D = math.sqrt(obj['x']**2 + obj['z']**2)
                obj['_D'] = D
                self.get_logger().info(
                    f"[TOTE_OBJ] {obj['name']}: "
                    f"pos=({obj['x']:.3f},{obj['y']:.3f},{obj['z']:.3f}) "
                    f"D={D:.3f}m w={obj.get('width',0):.3f}")
            # 토트 중앙에서 가장 가까운 물체 선택 (도달 가능 범위 내)
            cx = sum(o['x'] for o in objects) / len(objects)
            cz = sum(o['z'] for o in objects) / len(objects)
            for obj in objects:
                obj['_center_dist'] = math.sqrt((obj['x'] - cx)**2 + (obj['z'] - cz)**2)
            self.get_logger().info(
                f"[PICK] 토트 중앙=({cx:.3f},{cz:.3f})")

            reachable = [o for o in objects
                         if self.effective_min_reach <= o['_D'] <= self.effective_reach]
            if reachable:
                best = min(reachable, key=lambda o: o['_center_dist'])
            else:
                best = min(objects, key=lambda o: o['_center_dist'])
                self.get_logger().warn(
                    f"[PICK] 도달 가능 물체 없음 — {best['name']} D={best['_D']:.3f}m "
                    f"(min={self.effective_min_reach:.3f} max={self.effective_reach:.3f})")

            # 디버그용 물체 월드 좌표 저장
            self._last_obj_world = (best.get('wx', 0), best.get('wy', 0), best.get('wz', 0))

            self.get_logger().info(
                f"[PICK] ★ Unity: {best['name']} "
                f"pos=({best['x']:.3f}, {best['y']:.3f}, {best['z']:.3f}) "
                f"world=({best.get('wx',0):.3f}, {best.get('wy',0):.3f}, {best.get('wz',0):.3f}) "
                f"size=({best.get('width',0):.3f}, {best.get('height',0):.3f}, {best.get('depth',0):.3f}) "
                f"D={best['_D']:.3f}m (reach=[{self.effective_min_reach:.3f}, {self.effective_reach:.3f}])")

            # 3. IK (arm pivot 기준 x, z → yaw, elbow)
            target_x = best['x']
            target_z = best['z']
            D = best['_D']

            if D > self.effective_reach:
                scale = (self.effective_reach - 0.01) / D
                target_x *= scale
                target_z *= scale
                self.get_logger().warn(
                    f"[IK] 도달 범위 초과 → 스케일링 {scale:.2f}")
            elif D < self.effective_min_reach:
                scale = (self.effective_min_reach + 0.01) / D
                target_x *= scale
                target_z *= scale
                self.get_logger().warn(
                    f"[IK] 너무 가까움 D={D:.3f} < min={self.effective_min_reach:.3f} → 스케일링 {scale:.2f}")

            yaw, elbow = self._solve_scara_ik(target_x, target_z)
            yaw = max(-self.yaw_limit, min(self.yaw_limit, yaw))
            elbow = max(-self.elbow_limit, min(self.elbow_limit, elbow))

            # 4. 물체 크기 기반 그리퍼 각도
            obj_w = best.get('width', 0.08)
            obj_d = best.get('depth', 0.08)
            grip_width = min(obj_w, obj_d)  # 좁은 쪽으로 잡기
            open_angle, close_angle = self._compute_gripper_angles(grip_width)

            # 5. 피킹 높이 — arm_carriage 동적 계산
            # tip_Y ≈ 1.675 + arm_carriage (slot 무관, 독립 축)
            # 목표: tip_Y - obj_Y = GRIPPER_TIP_OFFSET (0.41m)
            # arm_carriage 한계: -1.0 ~ 3.5 (Unity joint limit)
            obj_y = best.get('y', 0)
            if hasattr(self, '_last_tip_world') and hasattr(self, '_last_obj_world'):
                tip_y_now = self._last_tip_world[1]
                obj_wy = self._last_obj_world[1]
                arm_now = self.current_joints[ARM_CARRIAGE]
                # 현재 arm에서 tip이 물체+offset 위치에 오려면 얼마나 내려야 하는지
                need_lower = tip_y_now - (obj_wy + self.gripper_tip_offset)
                pick_h = arm_now - need_lower
                pick_h = max(pick_h, self.arm_min)
                pick_h = min(pick_h, self.arm_max)
                self.get_logger().info(
                    f"[PICK] 동적높이: tip_Y={tip_y_now:.3f} obj_Y={obj_wy:.3f} "
                    f"need_lower={need_lower:.3f} → pick_h={pick_h:.3f} "
                    f"(arm: {arm_now:.3f}→{pick_h:.3f})")
            else:
                pick_h = self.pick_carriage_h
                self.get_logger().info(
                    f"[PICK] fallback pick_h={pick_h:.3f} (쿼리 데이터 없음)")
            self.get_logger().info(
                f"[PICK] obj_y(pivot기준)={obj_y:.3f}m "
                f"→ pick_carriage={pick_h:.3f}m")

            # 6. wrist_roll: 물체가 가로로 길면 0°, 세로로 길면 ±90°
            if obj_d > obj_w * self.wrist_roll_ratio:
                wrist_roll = math.radians(90.0)
                grip_width = obj_w  # 세로잡기니까 width로
                open_angle, close_angle = self._compute_gripper_angles(grip_width)
                self.get_logger().info(
                    f"[PICK] 세로 물체 → wrist_roll=90° grip_w={grip_width:.3f}m")
            elif obj_w > obj_d * self.wrist_roll_ratio:
                wrist_roll = 0.0
                self.get_logger().info(
                    f"[PICK] 가로 물체 → wrist_roll=0° grip_w={grip_width:.3f}m")
            else:
                wrist_roll = 0.0  # 정사각형에 가까우면 기본

        # 저장 (place에서 사용)
        self._last_open_angle = open_angle
        self._last_pick_h = pick_h  # place 높이 동적 계산용

        self.get_logger().info(
            f"[PICK] Final: yaw={math.degrees(yaw):.1f}° elbow={math.degrees(elbow):.1f}° "
            f"roll={math.degrees(wrist_roll):.1f}° "
            f"pick_h={pick_h:.3f}m open={math.degrees(open_angle):.1f}° "
            f"close={math.degrees(close_angle):.1f}°")

        # wrist_roll 진단
        wr_has_fb = 'wrist_roll' in self._received_joint_set
        self.get_logger().info(
            f"[PICK] wrist_roll feedback={'OK' if wr_has_fb else 'NO_FB!'}")

        # 7a. 팔 home으로 복귀 (retract 후 진동 방지)
        self._set_target(arm_yaw=0.0, arm_elbow=0.0)
        self._wait_for_arrival(timeout=5.0)

        # 7b. 접근 (approach height에서 IK 위치로)
        self._set_state(TaskState.IK_APPROACH)
        # approach: pick_h보다 0.3m 위 (충돌 방지)
        approach_for_pick = min(pick_h + self.approach_offset, 3.5)
        self._set_target(
            arm_yaw=yaw,
            arm_elbow=elbow,
            wrist_roll=wrist_roll,
            arm_carriage=approach_for_pick,
            gripper_right=open_angle,
            gripper_left=-open_angle,
            gripper_right2=-open_angle,
            gripper_left2=open_angle)
        self._wait_for_arrival(timeout=10.0)

        # 도착 후 실제 관절 상태 확인
        actual_x, actual_z = self._scara_fk(
            self.current_joints[ARM_YAW], self.current_joints[ARM_ELBOW])
        self.get_logger().info(
            f"[PICK] Arrived: yaw={math.degrees(self.current_joints[ARM_YAW]):.1f}° "
            f"elbow={math.degrees(self.current_joints[ARM_ELBOW]):.1f}° "
            f"→ FK pos=({actual_x:.3f}, {actual_z:.3f})")

        # ── 디버그: IK_APPROACH 도착 후 재쿼리 → 실제 wrist_roll 위치 비교 ──
        self._query_tote_objects(timeout=3.0)  # 재쿼리 (tip 위치 갱신)
        if hasattr(self, '_last_tip_world') and hasattr(self, '_last_obj_world'):
            tw_x, tw_y, tw_z = self._last_tip_world
            ow_x, ow_y, ow_z = self._last_obj_world
            dx, dz = tw_x - ow_x, tw_z - ow_z
            dist_xz = math.sqrt(dx**2 + dz**2)
            self.get_logger().info(
                f"[PICK_DEBUG] ★ ACTUAL tip=({tw_x:.3f},{tw_y:.3f},{tw_z:.3f}) "
                f"object=({ow_x:.3f},{ow_y:.3f},{ow_z:.3f}) "
                f"XZ_diff=({dx:.3f},{dz:.3f}) dist={dist_xz*100:.1f}cm")
        elif hasattr(self, '_last_obj_world'):
            # tip 없으면 FK 기반 (이론값)
            px, py, pz = self._last_pivot
            rx, ry, rz = self._last_right
            fx, fy, fz = self._last_forward
            gw_x = px + actual_x * rx + actual_z * fx
            gw_z = pz + actual_x * rz + actual_z * fz
            ow_x, ow_y, ow_z = self._last_obj_world
            self.get_logger().info(
                f"[PICK_DEBUG] FK-based(이론) gripper=({gw_x:.3f},_,{gw_z:.3f}) "
                f"object=({ow_x:.3f},_,{ow_z:.3f}) "
                f"diff=({gw_x-ow_x:.3f},{gw_z-ow_z:.3f})")

        # 8. 하강
        self._set_state(TaskState.LOWER_TO_PICK)
        self._set_target(arm_carriage=pick_h)
        self._wait_for_arrival(timeout=10.0)
        time.sleep(0.3)

        # 8b. 높이 디버그: 하강 후 그리퍼 tip Y vs 물체 Y 비교
        self._query_tote_objects(timeout=3.0)
        if hasattr(self, '_last_tip_world') and hasattr(self, '_last_obj_world'):
            tip_y = self._last_tip_world[1]
            obj_wy = self._last_obj_world[1]
            dy = tip_y - obj_wy
            self.get_logger().info(
                f"[HEIGHT_DEBUG] slot={self.current_joints[SLOT_CARRIAGE]:.3f} "
                f"arm={self.current_joints[ARM_CARRIAGE]:.3f} "
                f"tip_Y={tip_y:.3f} obj_Y={obj_wy:.3f} "
                f"diff_Y={dy:.3f}m ({dy*100:.1f}cm) "
                f"{'★ OK' if abs(dy - self.gripper_tip_offset) < 0.15 else '✗ TOO FAR'}")

        # 9. 그리퍼 닫기 (R2=−R1, L2=−L1)
        self._set_state(TaskState.GRIP_OBJECT)
        self._set_target(
            gripper_right=close_angle,
            gripper_left=-close_angle,
            gripper_right2=-close_angle,
            gripper_left2=close_angle)
        time.sleep(1.0)

        # 9a. 접착 판정 — 물리 그립 대신 아이템을 그리퍼에 접착
        self._send_tote_grip('attach_item')
        time.sleep(0.3)

        # 9b. 파지 성공 판단 (접착 모드: 팔이 목표에 도달했으면 성공)
        actual_x, actual_z = self._scara_fk(
            self.current_joints[ARM_YAW], self.current_joints[ARM_ELBOW])
        pos_error = math.sqrt((actual_x - target_x)**2 + (actual_z - target_z)**2)
        pick_success = pos_error < 0.05  # 5cm 이내 도달 = 성공

        self.get_logger().info(
            f"[GRIP_CHECK] 접착 모드: target=({target_x:.3f},{target_z:.3f}) "
            f"actual=({actual_x:.3f},{actual_z:.3f}) "
            f"error={pos_error*100:.1f}cm → "
            f"{'★ SUCCESS' if pick_success else '✗ FAIL'}")

        # 10. 리프트 (pick 위치에서 0.3m 위로)
        self._set_state(TaskState.LIFT_OBJECT)
        self._set_target(arm_carriage=approach_for_pick)
        self._wait_for_arrival(timeout=10.0)

        self.get_logger().info(
            f"[SEQ] ═══ Unity Query-Guided Pick Complete "
            f"({'SUCCESS' if pick_success else 'FAIL'}) ═══")

    # =================================================================
    # Rule-based Pick (fallback, 기존 유지)
    # =================================================================

    def _rule_based_pick(self):
        """VLA/카메라 없이 고정 위치 pick (fallback)"""
        self._set_target(arm_carriage=self.approach_h)
        self._set_target(
            gripper_right=self.grip_open, gripper_left=-self.grip_open,
            gripper_right2=-self.grip_open, gripper_left2=self.grip_open)
        self._wait_for_arrival(timeout=10.0)

        self._set_target(arm_carriage=self.place_h)
        self._wait_for_arrival(timeout=10.0)
        time.sleep(0.3)

        self._set_target(
            gripper_right=self.grip_close, gripper_left=-self.grip_close,
            gripper_right2=-self.grip_close, gripper_left2=self.grip_close)
        time.sleep(1.0)

        self._set_target(arm_carriage=self.approach_h)
        self._wait_for_arrival(timeout=10.0)

    def _set_state(self, state: TaskState):
        self.state = state
        self.get_logger().info(f"[SEQ] ── {state.name} ──")

    # =================================================================
    # FMS Bridge 연동
    # =================================================================

    def execute_action(self, action_type: int, tier: int = 0):
        """fms_nav2_bridge에서 직접 호출 가능"""
        self.target_tier = tier
        if action_type == 1:
            action = ActionType.PICKUP
        elif action_type == 2:
            action = ActionType.DROPOFF
        else:
            return 'failed'
        self._run_sequence(action)
        return 'success' if self.state == TaskState.IDLE else 'failed'


# =====================================================================
# Main
# =====================================================================

def main():
    import sys
    rclpy.init(args=sys.argv)
    node = LogisticsTaskSequencer()

    from rclpy.executors import MultiThreadedExecutor
    executor = MultiThreadedExecutor(num_threads=4)
    executor.add_node(node)

    try:
        executor.spin()
    except KeyboardInterrupt:
        node.get_logger().info("Shutting down...")
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
