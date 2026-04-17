import json
import math

from rclpy.node import Node
from geometry_msgs.msg import PoseStamped, Point
from std_msgs.msg import ColorRGBA, String
from visualization_msgs.msg import Marker, MarkerArray

from giraffe_robot.state import RobotState
from giraffe_robot.mission_state import MissionState
from giraffe_robot.constants import CartState, ActionType, ActionResult
from giraffe_robot.fms.command.reporter import Reporter
from giraffe_robot.ros.action_executor import ActionExecutor


class Navigator:
    """MissionState의 노드를 순회하며 Unity로 직접 이동 요청하고, 상태를 업데이트한다.
    Nav2 없이 target_pose/nav_result 토픽으로 Unity와 직접 통신."""

    def __init__(self, node: Node, state: RobotState, mission_state: MissionState,
                 reporter: Reporter, callback_group=None):
        self._node = node
        self._state = state
        self._mission = mission_state
        self._reporter = reporter
        self._logger = node.get_logger()

        # Unity 직접 이동: target_pose 발행, nav_result 구독
        self._target_pub = node.create_publisher(Point, 'target_pose', 10)
        self._result_sub = node.create_subscription(
            Point, 'nav_result', self._on_nav_result, 10)

        # Unity 이동 파라미터 설정 (nav_config 토픽으로 1회 발행)
        node.declare_parameter('robot_speed', 2.4)
        node.declare_parameter('robot_acceleration', 10.0)
        node.declare_parameter('robot_decel_distance', 0.5)
        node.declare_parameter('robot_arrival_threshold', 0.1)
        node.declare_parameter('robot_stuck_timeout', 10.0)

        self._config_pub = node.create_publisher(String, 'nav_config', 10)
        # 2초마다 구독자 확인 → 구독자 있으면 발행 후 중지
        self._config_timer = node.create_timer(2.0, self._try_publish_nav_config)
        self._config_sent = False

        # 작업 실행기 (tote_align + Unity task 서비스 호출)
        self._executor = ActionExecutor(node, reporter, callback_group)

        # 내부 상태
        self._navigating = False   # 이동 진행 중 여부
        self._working = False      # 작업(PICKUP 등) 진행 중 여부

        # 충돌 회피: collision_monitor 와 연동
        self._nav_state_pub = node.create_publisher(String, 'robot_nav_state', 10)
        node.create_subscription(
            String, 'speed_override', self._on_speed_override, 10)
        self._speed_override = 1.0       # 현재 속도 배율 (1.0 = 정상)
        self._collision_stopped = False  # 충돌 회피로 정지 중 여부

        # RViz2 미션 웨이포인트 시각화 (상대 경로 → /robot_XX/mission_waypoints)
        self._marker_pub = node.create_publisher(MarkerArray, 'mission_waypoints', 10)

        # 10Hz 루프
        node.create_timer(0.1, self._tick)
        self._logger.info('[Navigator] 초기화 완료 (Unity 직접 이동 모드)')

    # ------------------------------------------------------------------
    # Unity 이동 파라미터 1회 발행
    # ------------------------------------------------------------------
    def _try_publish_nav_config(self):
        if self._config_sent:
            return

        sub_count = self._config_pub.get_subscription_count()
        if sub_count == 0:
            self._logger.info('[Navigator] nav_config 대기 중 (subscribers=0)')
            return

        config = {
            'max_speed': self._node.get_parameter('robot_speed').value,
            'acceleration': self._node.get_parameter('robot_acceleration').value,
            'decel_distance': self._node.get_parameter('robot_decel_distance').value,
            'arrival_threshold': self._node.get_parameter('robot_arrival_threshold').value,
            'stuck_timeout': self._node.get_parameter('robot_stuck_timeout').value,
        }
        msg = String()
        msg.data = json.dumps(config)
        self._config_pub.publish(msg)
        self._config_sent = True
        self._config_timer.cancel()
        self._logger.info(
            f'[Navigator] ✔ nav_config 발행 완료 (subscribers={sub_count}) → {msg.data}'
        )

    # ------------------------------------------------------------------
    # 메인 루프 (10Hz)
    # ------------------------------------------------------------------
    def _tick(self):
        # collision_monitor 에 현재 상태 발행
        self._publish_nav_state()

        # ESTOP 처리
        if self._mission.estop:
            self._handle_estop()
            return

        # 충돌 회피 정지 중이면 대기
        if self._collision_stopped:
            return

        # 이미 작업 중이면 대기
        if self._working:
            return

        # 이동 중이면 대기
        if self._navigating:
            return

        # 다음 노드 확인
        node = self._mission.current_node()
        if node is None:
            # 미션 없거나 완료
            if self._state.cart_state != CartState.IDLE and self._mission.mission_id:
                self._state.cart_state = CartState.IDLE
                self._logger.info('[Navigator] 미션 완료 → IDLE')
            return

        # 새 노드로 이동 시작 — 전체 경로 대비 진행 상황 로깅
        total = len(self._mission.nodes)
        idx = self._mission.node_index
        self._logger.info(
            f'[Navigator] ── 미션 진행 [{idx+1}/{total}] ──'
        )
        for i, n in enumerate(self._mission.nodes):
            marker = '→' if i == idx else ' '
            self._logger.info(
                f'[Navigator]  {marker} [{i}] node={n.node_id} '
                f'({n.target_x:.2f}, {n.target_y:.2f}) action={n.action}'
            )
        self._publish_waypoint_markers()
        self._send_target(node)

    # ------------------------------------------------------------------
    # RViz2 미션 웨이포인트 마커 publish
    # ------------------------------------------------------------------
    def _publish_waypoint_markers(self):
        ma = MarkerArray()
        now = self._node.get_clock().now().to_msg()
        idx = self._mission.node_index
        nodes = self._mission.nodes

        # 1) 경로 연결선 (LINE_STRIP)
        line = Marker()
        line.header.frame_id = 'map'
        line.header.stamp = now
        line.ns = 'mission_path'
        line.id = 0
        line.type = Marker.LINE_STRIP
        line.action = Marker.ADD
        line.scale.x = 0.15  # 선 두께
        line.color = ColorRGBA(r=0.3, g=0.7, b=1.0, a=0.6)
        line.pose.orientation.w = 1.0
        for n in nodes:
            line.points.append(Point(x=float(n.target_x), y=float(n.target_y), z=0.1))
        ma.markers.append(line)

        # 2) 각 웨이포인트 구체
        for i, n in enumerate(nodes):
            m = Marker()
            m.header.frame_id = 'map'
            m.header.stamp = now
            m.ns = 'mission_nodes'
            m.id = i
            m.type = Marker.SPHERE
            m.action = Marker.ADD
            m.pose.position.x = float(n.target_x)
            m.pose.position.y = float(n.target_y)
            m.pose.position.z = 0.2
            m.pose.orientation.w = 1.0

            if i == idx:
                # 현재 목적지: 크고 빨간색
                m.scale.x = m.scale.y = m.scale.z = 0.8
                m.color = ColorRGBA(r=1.0, g=0.2, b=0.2, a=1.0)
            elif i < idx:
                # 완료된 노드: 작고 초록색
                m.scale.x = m.scale.y = m.scale.z = 0.3
                m.color = ColorRGBA(r=0.2, g=0.9, b=0.2, a=0.5)
            else:
                # 대기 중: 중간 노란색
                m.scale.x = m.scale.y = m.scale.z = 0.4
                m.color = ColorRGBA(r=1.0, g=0.8, b=0.0, a=0.7)
            ma.markers.append(m)

        # 3) 각 웨이포인트 번호 텍스트
        for i, n in enumerate(nodes):
            t = Marker()
            t.header.frame_id = 'map'
            t.header.stamp = now
            t.ns = 'mission_labels'
            t.id = i
            t.type = Marker.TEXT_VIEW_FACING
            t.action = Marker.ADD
            t.pose.position.x = float(n.target_x)
            t.pose.position.y = float(n.target_y)
            t.pose.position.z = 1.0
            t.pose.orientation.w = 1.0
            t.scale.z = 0.5  # 텍스트 크기
            t.color = ColorRGBA(r=1.0, g=1.0, b=1.0, a=1.0)
            t.text = f'{i}'
            ma.markers.append(t)

        self._marker_pub.publish(ma)

    # ------------------------------------------------------------------
    # Unity로 목표 좌표 전송
    # ------------------------------------------------------------------
    def _send_target(self, node):
        self._reporter.report_state(CartState.MOVING)
        self._state.current_mission_id = self._mission.mission_id

        msg = Point()
        msg.x = float(node.target_x)
        msg.y = float(node.target_y)
        msg.z = 0.0

        self._navigating = True
        self._logger.info(
            f'[Navigator] 이동 시작 node={node.node_id} '
            f'target=({node.target_x:.2f}, {node.target_y:.2f}) action={node.action}'
        )

        self._target_pub.publish(msg)

    # ------------------------------------------------------------------
    # Unity에서 도착/실패 결과 수신
    # ------------------------------------------------------------------
    def _on_nav_result(self, msg: Point):
        if not self._navigating:
            return

        # 충돌 회피 정지 중 받은 가짜 도착 결과 무시
        if self._collision_stopped:
            self._navigating = False
            return

        self._navigating = False

        if msg.z < 0:
            # z=-1: 이동 실패 (stuck timeout 등)
            self._logger.error(
                f'[Navigator] Unity 이동 실패 pos=({msg.x:.2f}, {msg.y:.2f})')
            self._on_nav_failed()
            return

        # 도착 성공 — 실제 위치 검증
        self._logger.info(
            f'[Navigator] 목적지 도착 pos=({msg.x:.2f}, {msg.y:.2f})')

        # 도착 위치를 state에 반영
        self._state.x = msg.x
        self._state.y = msg.y
        self._on_arrived()

    # ------------------------------------------------------------------
    # 도착 후 처리
    # ------------------------------------------------------------------
    def _on_arrived(self):
        node = self._mission.current_node()
        if node is None:
            return

        # 도착 거리 검증
        dx = self._state.x - float(node.target_x)
        dy = self._state.y - float(node.target_y)
        dist = math.sqrt(dx * dx + dy * dy)

        if dist > 1.0:
            self._logger.warn(
                f'[Navigator] 거짓 도착 감지 node={node.node_id} '
                f'dist={dist:.2f}m — 재시도')
            self._send_target(node)
            return

        action = node.action

        if action == ActionType.NONE:
            # 단순 통과 지점 → 즉시 성공 처리
            self._complete_node(ActionResult.SUCCESS)
        else:
            # PICKUP, DROPOFF, RESTOCK, CHARGE 등 → ActionExecutor에 위임
            self._reporter.report_state(CartState.WORKING)
            self._working = True
            self._logger.info(
                f'[Navigator] 작업 시작 node={node.node_id} action={action}'
            )
            self._executor.execute(node, self._on_action_done)

    def _on_action_done(self, result: int):
        """ActionExecutor 콜백 (별도 스레드에서 호출됨)."""
        self._working = False
        node = self._mission.current_node()
        if node is None:
            return

        self._logger.info(f'[Navigator] 작업 완료 node={node.node_id} result={result}')
        self._complete_node(result)

    # ------------------------------------------------------------------
    # 노드 완료 → 다음 노드로 이동
    # ------------------------------------------------------------------
    def _complete_node(self, result: int):
        node = self._mission.current_node()
        if node is None:
            return

        self._reporter.report_result(node.node_id, result)
        self._mission.node_index += 1

        if self._mission.is_complete():
            self._state.current_mission_id = ''
            self._reporter.report_state(CartState.IDLE)
            self._logger.info(f'[Navigator] 미션 완료 mission={self._mission.mission_id}')
        else:
            next_node = self._mission.current_node()
            self._logger.info(
                f'[Navigator] 다음 노드 [{self._mission.node_index}/{len(self._mission.nodes)}] '
                f'node={next_node.node_id}'
            )

    # ------------------------------------------------------------------
    # 충돌 회피: 상태 발행
    # ------------------------------------------------------------------
    def _publish_nav_state(self):
        cur = self._mission.current_node()
        info = {
            'cart_state': int(self._state.cart_state),
            'target_x': float(cur.target_x) if cur else 0.0,
            'target_y': float(cur.target_y) if cur else 0.0,
        }
        msg = String()
        msg.data = json.dumps(info)
        self._nav_state_pub.publish(msg)

    # ------------------------------------------------------------------
    # 충돌 회피: speed_override 수신
    # ------------------------------------------------------------------
    def _on_speed_override(self, msg: String):
        try:
            data = json.loads(msg.data)
        except json.JSONDecodeError:
            return

        # abort 신호: 미션 포기 → IDLE (FMS가 경로 재할당)
        if data.get('abort', False):
            self._collision_stopped = False
            self._navigating = False
            self._working = False
            self._speed_override = 1.0
            self._mission.mission_id = ''
            self._mission.nodes = []
            self._mission.node_index = 0
            self._state.current_mission_id = ''
            self._reporter.report_state(CartState.IDLE)
            self._logger.warn(
                '[Navigator] 충돌 회피: 미션 포기 → IDLE (FMS 경로 재할당 대기)')
            return

        new_factor = data.get('speed_factor', 1.0)
        prev_factor = self._speed_override
        self._speed_override = new_factor

        if new_factor == 0.0 and not self._collision_stopped:
            # 정지: 현재 위치를 target으로 재발행
            self._collision_stopped = True
            self._reporter.report_state(CartState.AVOIDING)
            stop_msg = Point(x=self._state.x, y=self._state.y, z=0.0)
            self._target_pub.publish(stop_msg)
            self._logger.info('[Navigator] 충돌 회피: STOP')

        elif new_factor > 0.0 and self._collision_stopped:
            # 재개: 원래 target 재발행
            self._collision_stopped = False
            cur = self._mission.current_node()
            if cur and self._navigating:
                self._logger.info(
                    f'[Navigator] 충돌 회피 해제: 이동 재개 → '
                    f'({cur.target_x:.2f}, {cur.target_y:.2f})')
                self._send_target(cur)
            elif cur and not self._navigating:
                self._reporter.report_state(CartState.MOVING)
                self._send_target(cur)

    # ------------------------------------------------------------------
    # 실패 처리
    # ------------------------------------------------------------------
    def _on_nav_failed(self):
        self._navigating = False

        node = self._mission.current_node()
        if node is None:
            return

        self._state.current_mission_id = ''
        self._reporter.report_result(node.node_id, ActionResult.PATH_BLOCKED)
        self._reporter.report_state(CartState.ERROR)
        self._logger.error(f'[Navigator] 이동 실패 node={node.node_id} → ERROR')

    # ------------------------------------------------------------------
    # ESTOP 처리
    # ------------------------------------------------------------------
    def _handle_estop(self):
        if self._navigating:
            self._logger.warn('[Navigator] ESTOP → 이동 중지')
            # 목표 해제를 위해 현재 위치를 target으로 재발행 (로봇 정지)
            msg = Point()
            msg.x = self._state.x
            msg.y = self._state.y
            msg.z = 0.0
            self._target_pub.publish(msg)
            self._navigating = False

        if self._working:
            self._working = False
