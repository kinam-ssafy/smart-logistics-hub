#!/usr/bin/env python3
"""
FMS-Nav2 Bridge v2 — Grid-Step Hybrid Navigation
=================================================
하이브리드 격자 기반 자율주행 브릿지.

설계 원칙:
  - FMS가 격자 경로(노드 시퀀스)를 내려줌
  - 로봇은 한 격자씩 Nav2로 이동하며 통행 가능 여부를 검증
  - 일시적 장애물 → 로컬에서 N초 대기 후 재시도 (서버 왕복 없음)
  - 지속적 장애물 → 대안 경로 시도 → 없으면 서버에 reroute 요청
  - 격자 간 이동 중 막히면 → 출발 노드로 후퇴하여 격자 일관성 유지

주요 개선 (v1 대비):
  1. costmap 기반 사전 통행 검사 (Nav2 full planning 전에 경량 체크)
  2. 일시적/지속적 장애물 2단계 분류
  3. 서버 사전 제공 대안 경로 (alternate_paths) 로컬 전환
  4. 격자 중간 위치 추적 및 후퇴 로직
  5. 레이턴시 최소화: 대안 경로 → 로컬 대기 → 서버 요청 순서
"""

import rclpy
from rclpy.node import Node
from rclpy.action import ActionClient
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.executors import MultiThreadedExecutor

from nav2_msgs.action import NavigateToPose
from nav2_msgs.srv import GetCostmap
from nav_msgs.msg import Odometry, OccupancyGrid
from geometry_msgs.msg import PoseStamped, Twist
from action_msgs.msg import GoalStatus

import grpc
import threading
import queue
import time
import math
import sys
import os
import copy

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'proto_gen'))

try:
    import fms_pb2
    import fms_pb2_grpc
    GRPC_AVAILABLE = True
except ImportError:
    GRPC_AVAILABLE = False


# =====================================================================
# Constants
# =====================================================================
class ObstacleClass:
    """장애물 분류"""
    NONE = 0
    TRANSIENT = 1   # 사람, 이동 중 로봇 → 잠깐 기다리면 해소
    PERSISTENT = 2  # 고장 로봇, 낙하 화물 → 우회 필요


class GridStepResult:
    """한 격자 이동 결과"""
    SUCCESS = 'success'
    BLOCKED_TRANSIENT = 'blocked_transient'
    BLOCKED_PERSISTENT = 'blocked_persistent'
    NAV_FAILED = 'nav_failed'
    ESTOP = 'estop'
    TIMEOUT = 'timeout'


# =====================================================================
# Main Bridge Node
# =====================================================================
class FMSNav2Bridge(Node):

    def __init__(self):
        super().__init__('fms_nav2_bridge')

        # --- Parameters ---
        self.declare_parameter('cart_id', 1)
        self.declare_parameter('fms_server_address', 'localhost:50051')
        self.declare_parameter('robot_namespace', 'robot_01')
        self.declare_parameter('status_publish_rate', 2.0)
        self.declare_parameter('coordinate_offset_x', 0.0)
        self.declare_parameter('coordinate_offset_y', 0.0)
        self.declare_parameter('coordinate_scale', 1.0)

        # Grid-step navigation parameters
        self.declare_parameter('grid_step_timeout', 30.0)      # 격자 1칸 이동 타임아웃
        self.declare_parameter('transient_wait_sec', 5.0)       # 일시적 장애물 대기 시간
        self.declare_parameter('transient_max_retries', 3)      # 대기 후 재시도 횟수
        self.declare_parameter('costmap_blocked_threshold', 90)  # costmap 값 이 이상이면 blocked
        self.declare_parameter('retreat_on_mid_block', True)     # 격자 중간 block시 후퇴 여부
        self.declare_parameter('reroute_request_timeout', 10.0)  # 서버 reroute 응답 대기

        self.cart_id = self.get_parameter('cart_id').value
        self.fms_address = self.get_parameter('fms_server_address').value
        self.robot_ns = self.get_parameter('robot_namespace').value
        self.status_rate = self.get_parameter('status_publish_rate').value
        self.coord_offset_x = self.get_parameter('coordinate_offset_x').value
        self.coord_offset_y = self.get_parameter('coordinate_offset_y').value
        self.coord_scale = self.get_parameter('coordinate_scale').value

        self.grid_step_timeout = self.get_parameter('grid_step_timeout').value
        self.transient_wait = self.get_parameter('transient_wait_sec').value
        self.transient_max_retries = self.get_parameter('transient_max_retries').value
        self.costmap_threshold = self.get_parameter('costmap_blocked_threshold').value
        self.retreat_enabled = self.get_parameter('retreat_on_mid_block').value
        self.reroute_timeout = self.get_parameter('reroute_request_timeout').value

        # --- Robot State ---
        self.current_x = 0.0
        self.current_y = 0.0
        self.current_yaw = 0.0
        self.battery_level = 100.0
        self.cart_state = 1  # IDLE
        self.current_mission_id = ''
        self.last_node_id = ''
        self.last_action_result = 0
        self.estop_active = False
        self.mission_active = False

        # Grid tracking
        self.current_grid_node_id = ''     # 현재 로봇이 위치한 격자 노드
        self.current_node_index = 0
        self.total_node_count = 0
        self.active_path_id = 'primary'
        self.obstacle_report = None        # 현재 장애물 정보

        # Alternate paths from server
        self.alternate_paths = []

        # Reroute synchronization
        self.reroute_event = threading.Event()
        self.reroute_command = None

        # Local costmap data
        self.local_costmap = None
        self.local_costmap_info = None

        self.cb_group = ReentrantCallbackGroup()

        # --- Nav2 Action Client ---
        self.nav_client = ActionClient(
            self, NavigateToPose, 'navigate_to_pose',
            callback_group=self.cb_group
        )

        # --- Subscribers ---
        self.odom_sub = self.create_subscription(
            Odometry, f'/{self.robot_ns}/odom',
            self.odom_callback, 10,
            callback_group=self.cb_group
        )

        # Local costmap 구독 (통행 가능 여부 사전 체크용)
        self.costmap_sub = self.create_subscription(
            OccupancyGrid, '/local_costmap/costmap',
            self.costmap_callback, 5,
            callback_group=self.cb_group
        )

        # --- Publishers ---
        self.cmd_vel_pub = self.create_publisher(
            Twist, f'/{self.robot_ns}/cmd_vel', 10
        )

        # --- gRPC ---
        self.status_queue = queue.Queue(maxsize=100)
        self.grpc_channel = None
        self.grpc_stub = None
        self.grpc_connected = False

        self._current_goal_handle = None

        self.get_logger().info('=== FMS-Nav2 Bridge v2 (Grid-Step Hybrid) ===')
        self.get_logger().info(f'  Cart ID: {self.cart_id}')
        self.get_logger().info(f'  Transient wait: {self.transient_wait}s x {self.transient_max_retries} retries')
        self.get_logger().info(f'  Costmap block threshold: {self.costmap_threshold}')
        self.get_logger().info(f'  Retreat on mid-block: {self.retreat_enabled}')

        if GRPC_AVAILABLE:
            self.grpc_thread = threading.Thread(target=self.grpc_worker, daemon=True)
            self.grpc_thread.start()
        else:
            self.get_logger().warn('gRPC not available — Nav2-only mode')

        self.status_timer = self.create_timer(
            1.0 / self.status_rate, self.publish_status,
            callback_group=self.cb_group
        )

        self.nav_ready = False
        self.nav_check_timer = self.create_timer(
            2.0, self.check_nav_ready, callback_group=self.cb_group
        )

    # =================================================================
    # Callbacks
    # =================================================================
    def odom_callback(self, msg: Odometry):
        self.current_x = msg.pose.pose.position.x
        self.current_y = msg.pose.pose.position.y
        q = msg.pose.pose.orientation
        siny_cosp = 2.0 * (q.w * q.z + q.x * q.y)
        cosy_cosp = 1.0 - 2.0 * (q.y * q.y + q.z * q.z)
        self.current_yaw = math.atan2(siny_cosp, cosy_cosp)

    def costmap_callback(self, msg: OccupancyGrid):
        self.local_costmap = msg.data
        self.local_costmap_info = msg.info

    def check_nav_ready(self):
        if self.nav_client.server_is_ready():
            self.nav_ready = True
            self.get_logger().info('Nav2 action server ready!')
            self.nav_check_timer.cancel()

    # =================================================================
    # Coordinate Transform
    # =================================================================
    def fms_to_map(self, fms_x, fms_y):
        return (fms_x * self.coord_scale + self.coord_offset_x,
                fms_y * self.coord_scale + self.coord_offset_y)

    def map_to_fms(self, map_x, map_y):
        return ((map_x - self.coord_offset_x) / self.coord_scale,
                (map_y - self.coord_offset_y) / self.coord_scale)

    # =================================================================
    # Costmap-based Pre-check (경량 통행 검사)
    # =================================================================
    def check_grid_passable(self, map_x, map_y):
        """
        Nav2 full planning 전에 local costmap으로 목표 격자의 통행 가능 여부를 검사.
        costmap 값이 threshold 이상이면 blocked.

        Returns: (passable: bool, cost: int)
        """
        if self.local_costmap is None or self.local_costmap_info is None:
            return True, 0  # costmap 없으면 일단 통과

        info = self.local_costmap_info
        # map 좌표 → costmap 셀 인덱스
        cell_x = int((map_x - info.origin.position.x) / info.resolution)
        cell_y = int((map_y - info.origin.position.y) / info.resolution)

        if cell_x < 0 or cell_x >= info.width or cell_y < 0 or cell_y >= info.height:
            return True, 0  # costmap 범위 밖은 판단 불가 → 통과

        idx = cell_y * info.width + cell_x
        if idx >= len(self.local_costmap):
            return True, 0

        cost = self.local_costmap[idx]

        # -1 (unknown) → 통과, 0~threshold 미만 → 통과, threshold 이상 → blocked
        if cost < 0:
            return True, 0
        passable = cost < self.costmap_threshold
        return passable, cost

    # =================================================================
    # Obstacle Classification (일시적 vs 지속적)
    # =================================================================
    def classify_obstacle(self, map_x, map_y, retry_count):
        """
        장애물 유형 분류.

        판단 기준:
          - 첫 감지 시 → TRANSIENT로 가정 (사람, 다른 로봇일 가능성)
          - transient_max_retries 초과 → PERSISTENT로 승격 (치워지지 않음)

        향후 확장: LiDAR 포인트 클라우드 분석으로 물체 크기/이동 여부 판별
        """
        if retry_count < self.transient_max_retries:
            return ObstacleClass.TRANSIENT
        return ObstacleClass.PERSISTENT

    # =================================================================
    # Grid-Step Navigation (핵심 로직)
    # =================================================================
    def navigate_grid_step(self, node, prev_node=None):
        """
        격자 한 칸 이동. Nav2로 실제 주행 가능 여부를 검증하며 이동.

        Returns: GridStepResult
        """
        map_x, map_y = self.fms_to_map(node.target_x, node.target_y)
        yaw = node.target_yaw if hasattr(node, 'target_yaw') and node.target_yaw != 0 else 0.0
        retry_count = 0

        while retry_count <= self.transient_max_retries:
            if self.estop_active:
                return GridStepResult.ESTOP

            # --- Step 1: Costmap 사전 체크 (경량, ~1ms) ---
            passable, cost = self.check_grid_passable(map_x, map_y)

            if not passable:
                obstacle_type = self.classify_obstacle(map_x, map_y, retry_count)

                if obstacle_type == ObstacleClass.TRANSIENT:
                    # 일시적 장애물: 서버 왕복 없이 로컬 대기
                    retry_count += 1
                    self.cart_state = 3  # AVOIDING
                    self.obstacle_report = self._build_obstacle_report(
                        node, ObstacleClass.TRANSIENT, retry_count)
                    self.get_logger().info(
                        f'  Transient obstacle at {node.node_id} '
                        f'(cost={cost}) — waiting {self.transient_wait}s '
                        f'[{retry_count}/{self.transient_max_retries}]')
                    time.sleep(self.transient_wait)
                    continue  # costmap 재체크

                else:
                    # 지속적 장애물: 이 격자는 안 됨
                    self.obstacle_report = self._build_obstacle_report(
                        node, ObstacleClass.PERSISTENT, retry_count)
                    self.get_logger().warn(
                        f'  Persistent obstacle at {node.node_id} '
                        f'(cost={cost}, retries={retry_count})')
                    return GridStepResult.BLOCKED_PERSISTENT

            # --- Step 2: Nav2로 실제 이동 ---
            self.cart_state = 2  # MOVING
            self.obstacle_report = None
            nav_success = self._execute_nav2_goal(map_x, map_y, yaw)

            if nav_success:
                self.current_grid_node_id = node.node_id
                return GridStepResult.SUCCESS

            # Nav2 실패 — costmap에는 안 잡혔지만 이동 중 막힘
            # 격자 중간에서 막혔으면 출발 노드로 후퇴
            if self.retreat_enabled and prev_node is not None:
                self._retreat_to_node(prev_node)

            retry_count += 1
            obstacle_type = self.classify_obstacle(map_x, map_y, retry_count)

            if obstacle_type == ObstacleClass.TRANSIENT:
                self.cart_state = 3  # AVOIDING
                self.obstacle_report = self._build_obstacle_report(
                    node, ObstacleClass.TRANSIENT, retry_count)
                self.get_logger().info(
                    f'  Nav2 failed at {node.node_id} — '
                    f'transient wait [{retry_count}/{self.transient_max_retries}]')
                time.sleep(self.transient_wait)
            else:
                self.obstacle_report = self._build_obstacle_report(
                    node, ObstacleClass.PERSISTENT, retry_count)
                return GridStepResult.BLOCKED_PERSISTENT

        # 재시도 소진
        self.obstacle_report = self._build_obstacle_report(
            node, ObstacleClass.PERSISTENT, retry_count)
        return GridStepResult.BLOCKED_PERSISTENT

    def _retreat_to_node(self, prev_node):
        """격자 중간에서 막혔을 때 출발 노드로 후퇴"""
        prev_x, prev_y = self.fms_to_map(prev_node.target_x, prev_node.target_y)
        dist = math.sqrt(
            (self.current_x - prev_x)**2 + (self.current_y - prev_y)**2)

        if dist < 0.3:
            return  # 이미 출발 노드 근처

        self.get_logger().info(
            f'  Retreating to {prev_node.node_id} (dist={dist:.2f}m)')
        self._execute_nav2_goal(prev_x, prev_y, 0.0)
        self.current_grid_node_id = prev_node.node_id

    def _execute_nav2_goal(self, x, y, yaw):
        """Nav2 NavigateToPose 호출 (단일 격자 이동)"""
        if not self.nav_ready:
            self.get_logger().error('Nav2 not ready!')
            return False

        goal_msg = NavigateToPose.Goal()
        goal_msg.pose = PoseStamped()
        goal_msg.pose.header.frame_id = 'map'
        goal_msg.pose.header.stamp = self.get_clock().now().to_msg()
        goal_msg.pose.pose.position.x = x
        goal_msg.pose.pose.position.y = y
        goal_msg.pose.pose.orientation.z = math.sin(yaw / 2.0)
        goal_msg.pose.pose.orientation.w = math.cos(yaw / 2.0)

        send_future = self.nav_client.send_goal_async(
            goal_msg, feedback_callback=self._nav_feedback)
        rclpy.spin_until_future_complete(self, send_future, timeout_sec=10.0)

        goal_handle = send_future.result()
        if not goal_handle or not goal_handle.accepted:
            return False

        self._current_goal_handle = goal_handle

        result_future = goal_handle.get_result_async()
        rclpy.spin_until_future_complete(
            self, result_future, timeout_sec=self.grid_step_timeout)

        result = result_future.result()
        if result is None:
            goal_handle.cancel_goal_async()
            return False

        return result.status == GoalStatus.STATUS_SUCCEEDED

    def _nav_feedback(self, feedback_msg):
        remaining = feedback_msg.feedback.distance_remaining
        if not hasattr(self, '_last_fb') or time.time() - self._last_fb > 3.0:
            self._last_fb = time.time()
            self.get_logger().info(f'    Nav2 remaining: {remaining:.2f}m')

    # =================================================================
    # Mission Execution (격자 단위 순차 이동)
    # =================================================================
    def execute_mission(self, mission_id, nodes, alternate_paths=None):
        """미션 실행: 격자 노드를 하나씩 이동"""
        self.current_mission_id = mission_id
        self.total_node_count = len(nodes)
        self.active_path_id = 'primary'
        self.alternate_paths = list(alternate_paths) if alternate_paths else []
        self.mission_active = True

        self.get_logger().info(
            f'Mission {mission_id}: {len(nodes)} nodes, '
            f'{len(self.alternate_paths)} alternate paths')

        current_nodes = list(nodes)
        node_idx = 0

        while node_idx < len(current_nodes):
            if self.estop_active or not rclpy.ok():
                self.mission_active = False
                return

            node = current_nodes[node_idx]
            prev_node = current_nodes[node_idx - 1] if node_idx > 0 else None
            self.current_node_index = node_idx
            self.last_node_id = node.node_id

            self.get_logger().info(
                f'[{node_idx+1}/{len(current_nodes)}] '
                f'Moving to {node.node_id} '
                f'({node.target_x:.2f}, {node.target_y:.2f})')

            # --- 격자 한 칸 이동 ---
            result = self.navigate_grid_step(node, prev_node)

            if result == GridStepResult.SUCCESS:
                self.last_action_result = 1  # SUCCESS

                # 도착 후 액션 실행
                if node.action != 0:
                    self.cart_state = 4  # WORKING
                    self.execute_node_action(node)

                node_idx += 1
                continue

            if result == GridStepResult.ESTOP:
                self.mission_active = False
                return

            if result == GridStepResult.BLOCKED_PERSISTENT:
                # --- 대안 경로 탐색 (서버 왕복 없음) ---
                alt_nodes = self._find_alternate_path(node_idx)

                if alt_nodes is not None:
                    self.get_logger().info(
                        f'  Switching to alternate path: {self.active_path_id}')
                    current_nodes = alt_nodes
                    node_idx = 0  # 대안 경로 처음부터
                    continue

                # --- 대안도 없음 → 서버에 reroute 요청 ---
                self.get_logger().warn(
                    f'  No alternate path — requesting reroute from FMS')
                rerouted = self._request_reroute(node)

                if rerouted:
                    current_nodes = list(self.reroute_command.nodes)
                    self.alternate_paths = list(
                        self.reroute_command.alternate_paths) \
                        if self.reroute_command.alternate_paths else []
                    self.total_node_count = len(current_nodes)
                    node_idx = 0
                    self.active_path_id = 'primary'
                    self.get_logger().info(
                        f'  Reroute received: {len(current_nodes)} new nodes')
                    continue
                else:
                    # reroute 실패 → 미션 중단
                    self.cart_state = 6  # ERROR
                    self.last_action_result = 4  # PATH_BLOCKED
                    self.mission_active = False
                    self.get_logger().error(
                        f'  Reroute timeout — mission aborted')
                    return

        # 모든 노드 완료
        self.cart_state = 1  # IDLE
        self.mission_active = False
        self.obstacle_report = None
        self.get_logger().info(f'Mission {mission_id} completed!')

    def _find_alternate_path(self, blocked_node_index):
        """
        서버가 사전 제공한 대안 경로 중 현재 상황에 맞는 것을 찾아 전환.
        서버 왕복 없이 로컬에서 즉시 처리.
        """
        candidates = []
        for alt in self.alternate_paths:
            if alt.diverge_after_node_index <= blocked_node_index:
                candidates.append(alt)

        if not candidates:
            return None

        # 우선순위 순 정렬
        candidates.sort(key=lambda a: a.priority)

        for alt in candidates:
            # 대안 경로의 첫 번째 노드도 costmap 체크
            if alt.nodes:
                first = alt.nodes[0]
                mx, my = self.fms_to_map(first.target_x, first.target_y)
                passable, _ = self.check_grid_passable(mx, my)
                if passable:
                    self.active_path_id = alt.path_id
                    return list(alt.nodes)

        return None

    def _request_reroute(self, blocked_node):
        """서버에 경로 재할당 요청하고 응답 대기"""
        self.cart_state = 7  # WAITING_REROUTE
        self.last_action_result = 6  # REROUTE_REQUESTED

        # 장애물 정보를 status에 실어 보냄 (publish_status가 주기적으로 전송)
        self.reroute_event.clear()
        self.reroute_command = None

        # 서버 응답 대기 (grpc_worker가 CMD_REROUTE 수신 시 event.set())
        got_response = self.reroute_event.wait(timeout=self.reroute_timeout)

        if got_response and self.reroute_command is not None:
            return True
        return False

    # =================================================================
    # Node Action Execution
    # =================================================================
    def execute_node_action(self, node):
        action = node.action
        if action == 0:
            return True
        elif action == 1:  # PICKUP
            self.get_logger().info(
                f'  PICKUP: {node.target_item} (floor={node.target_floor})')
            time.sleep(3.0)
        elif action == 2:  # DROPOFF
            self.get_logger().info(f'  DROPOFF: {node.target_item}')
            time.sleep(3.0)
        elif action == 3:  # CHARGE
            self.cart_state = 5
            time.sleep(2.0)
        elif action == 4:  # HUMAN_ASSIST
            self.get_logger().info(f'  Waiting for human assist')
            time.sleep(5.0)
        elif action == 5:  # RESTOCK
            self.get_logger().info(f'  RESTOCK: {node.target_item}')
            time.sleep(3.0)
        return True

    # =================================================================
    # E-STOP / Resume
    # =================================================================
    def execute_estop(self):
        self.estop_active = True
        self.cart_state = 6
        if self._current_goal_handle:
            self._current_goal_handle.cancel_goal_async()
        stop = Twist()
        for _ in range(10):
            self.cmd_vel_pub.publish(stop)
            time.sleep(0.05)
        self.get_logger().warn('!!! E-STOP !!!')

    def execute_resume(self):
        self.estop_active = False
        self.cart_state = 1
        self.get_logger().info('E-STOP released')

    # =================================================================
    # gRPC Communication
    # =================================================================
    def grpc_worker(self):
        while rclpy.ok():
            try:
                self.get_logger().info(f'Connecting to FMS: {self.fms_address}')
                self.grpc_channel = grpc.insecure_channel(self.fms_address)
                self.grpc_stub = fms_pb2_grpc.FleetManagementStub(self.grpc_channel)
                responses = self.grpc_stub.ControlStream(self.status_generator())
                self.grpc_connected = True
                self.get_logger().info('FMS gRPC stream connected!')

                for command in responses:
                    self.handle_fms_command(command)

            except grpc.RpcError as e:
                self.get_logger().warn(f'gRPC error: {e.code()}')
                self.grpc_connected = False
            except Exception as e:
                self.get_logger().error(f'gRPC error: {e}')
                self.grpc_connected = False

            self.get_logger().info('FMS reconnecting in 5s...')
            time.sleep(5)

    def status_generator(self):
        while rclpy.ok():
            try:
                status = self.status_queue.get(timeout=1.0)
                if status:
                    yield status
            except queue.Empty:
                s = self.build_status()
                if s:
                    yield s

    def handle_fms_command(self, command):
        cmd_type = command.command_type

        if cmd_type == 1:  # ESTOP
            self.execute_estop()
            return

        if cmd_type == 2:  # RESUME
            self.execute_resume()
            return

        if cmd_type == 3:  # REROUTE (서버가 새 경로 응답)
            self.get_logger().info('Reroute received from FMS')
            self.reroute_command = command
            self.reroute_event.set()
            return

        # CMD_MISSION
        nodes = list(command.nodes)
        alt_paths = list(command.alternate_paths) if command.alternate_paths else []

        if not nodes:
            self.get_logger().warn(f'Empty mission: {command.mission_id}')
            return

        self.get_logger().info(
            f'Mission: {command.mission_id}, '
            f'{len(nodes)} nodes, {len(alt_paths)} alternates')

        mission_thread = threading.Thread(
            target=self.execute_mission,
            args=(command.mission_id, nodes, alt_paths),
            daemon=True
        )
        mission_thread.start()

    # =================================================================
    # Status Building
    # =================================================================
    def publish_status(self):
        status = self.build_status()
        if status:
            try:
                self.status_queue.put_nowait(status)
            except queue.Full:
                pass

    def build_status(self):
        if not GRPC_AVAILABLE:
            return None

        fms_x, fms_y = self.map_to_fms(self.current_x, self.current_y)

        status = fms_pb2.CartStatus()
        status.cart_id = self.cart_id
        status.x = fms_x
        status.y = fms_y
        status.yaw = self.current_yaw
        status.state = self.cart_state
        status.battery_level = self.battery_level
        status.current_mission_id = self.current_mission_id
        status.last_processed_node_id = self.last_node_id
        status.last_action_result = self.last_action_result
        status.timestamp.GetCurrentTime()

        # v2 fields
        status.current_grid_node_id = self.current_grid_node_id
        status.current_node_index = self.current_node_index
        status.total_node_count = self.total_node_count
        status.active_path_id = self.active_path_id

        if self.obstacle_report:
            status.obstacle_report.CopyFrom(self.obstacle_report)

        return status

    def _build_obstacle_report(self, node, obstacle_type, retry_count):
        if not GRPC_AVAILABLE:
            return None
        report = fms_pb2.ObstacleReport()
        report.blocked_node_id = node.node_id
        report.blocked_x = node.target_x
        report.blocked_y = node.target_y
        report.obstacle_type = obstacle_type
        report.retry_count = retry_count
        return report

    # =================================================================
    # Cleanup
    # =================================================================
    def destroy_node(self):
        if self.grpc_channel:
            self.grpc_channel.close()
        super().destroy_node()


def main(args=None):
    rclpy.init(args=args)
    bridge = FMSNav2Bridge()
    executor = MultiThreadedExecutor(num_threads=4)
    executor.add_node(bridge)
    try:
        executor.spin()
    except KeyboardInterrupt:
        pass
    finally:
        bridge.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
