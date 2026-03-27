import math

from rclpy.node import Node
from rclpy.action import ActionClient
from action_msgs.msg import GoalStatus
from nav2_msgs.action import NavigateToPose
from geometry_msgs.msg import PoseStamped, Point
from std_msgs.msg import ColorRGBA
from visualization_msgs.msg import Marker, MarkerArray

from giraffe_robot.state import RobotState
from giraffe_robot.mission_state import MissionState
from giraffe_robot.constants import CartState, ActionType, ActionResult
from giraffe_robot.fms.command.reporter import Reporter
from giraffe_robot.ros.action_executor import ActionExecutor


class Navigator:
    """MissionState의 노드를 순회하며 Nav2로 이동하고, 상태를 업데이트한다."""

    def __init__(self, node: Node, state: RobotState, mission_state: MissionState,
                 reporter: Reporter, callback_group=None):
        self._node = node
        self._state = state
        self._mission = mission_state
        self._reporter = reporter
        self._logger = node.get_logger()

        # Nav2 action client (상대 경로 — 네임스페이스에 따라 자동 해석)
        # /robot_01 ns → /robot_01/navigate_to_pose
        self._nav_client = ActionClient(node, NavigateToPose, 'navigate_to_pose')

        # 작업 실행기 (tote_align + Unity task 서비스 호출)
        self._executor = ActionExecutor(node, reporter, callback_group)

        # 내부 상태
        self._goal_handle = None   # 현재 활성 Nav2 goal
        self._navigating = False   # Nav2 goal 진행 중 여부
        self._working = False      # 작업(PICKUP 등) 진행 중 여부

        # RViz2 미션 웨이포인트 시각화 (상대 경로 → /robot_XX/mission_waypoints)
        self._marker_pub = node.create_publisher(MarkerArray, 'mission_waypoints', 10)

        # 10Hz 루프
        node.create_timer(0.1, self._tick)
        self._logger.info('[Navigator] 초기화 완료')

    # ------------------------------------------------------------------
    # 메인 루프 (10Hz)
    # ------------------------------------------------------------------
    def _tick(self):
        # ESTOP 처리
        if self._mission.estop:
            self._handle_estop()
            return

        # 이미 작업 중이면 대기
        if self._working:
            return

        # Nav2 이동 중이면 대기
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
        self._send_nav_goal(node)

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
    # Nav2 goal 전송
    # ------------------------------------------------------------------
    def _send_nav_goal(self, node):
        self._reporter.report_state(CartState.MOVING)
        self._state.current_mission_id = self._mission.mission_id

        goal = NavigateToPose.Goal()
        goal.pose = PoseStamped()
        goal.pose.header.frame_id = 'map'
        goal.pose.header.stamp = self._node.get_clock().now().to_msg()
        goal.pose.pose.position.x = float(node.target_x)
        goal.pose.pose.position.y = float(node.target_y)
        goal.pose.pose.position.z = 0.0
        goal.pose.pose.orientation.w = 1.0  # yaw=0 (옴니이므로 방향 무관)

        self._navigating = True
        self._logger.info(
            f'[Navigator] 이동 시작 node={node.node_id} '
            f'target=({node.target_x:.2f}, {node.target_y:.2f}) action={node.action}'
        )

        self._nav_client.wait_for_server(timeout_sec=5.0)
        future = self._nav_client.send_goal_async(goal, feedback_callback=self._on_nav_feedback)
        future.add_done_callback(self._on_goal_accepted)

    def _on_goal_accepted(self, future):
        goal_handle = future.result()
        if not goal_handle.accepted:
            self._logger.error('[Navigator] Nav2 goal 거부됨')
            self._on_nav_failed()
            return

        self._goal_handle = goal_handle
        result_future = goal_handle.get_result_async()
        result_future.add_done_callback(self._on_nav_result)

    def _on_nav_feedback(self, feedback_msg):
        # Nav2 진행 피드백 (필요 시 로깅)
        pass

    def _on_nav_result(self, future):
        result = future.result()
        status = result.status
        self._navigating = False
        self._goal_handle = None

        if status == GoalStatus.STATUS_SUCCEEDED:
            self._logger.info('[Navigator] 목적지 도착')
            self._on_arrived()
        elif status == GoalStatus.STATUS_CANCELED:
            self._logger.info('[Navigator] Nav2 goal 취소됨')
        else:
            self._logger.error(f'[Navigator] Nav2 실패 status={status}')
            self._on_nav_failed()

    # ------------------------------------------------------------------
    # 도착 후 처리
    # ------------------------------------------------------------------
    def _on_arrived(self):
        node = self._mission.current_node()
        if node is None:
            return

        # 실제 도착 검증 — Nav2가 TF 에러로 거짓 성공을 반환하는 경우 방지
        dx = self._state.x - float(node.target_x)
        dy = self._state.y - float(node.target_y)
        dist = math.sqrt(dx * dx + dy * dy)

        if dist > 1.0:
            self._logger.warn(
                f'[Navigator] 거짓 도착 감지 node={node.node_id} '
                f'dist={dist:.2f}m — 재시도')
            self._send_nav_goal(node)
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
    # 실패 처리
    # ------------------------------------------------------------------
    def _on_nav_failed(self):
        self._navigating = False
        self._goal_handle = None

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
        if self._navigating and self._goal_handle is not None:
            self._logger.warn('[Navigator] ESTOP → Nav2 goal 취소')
            self._goal_handle.cancel_goal_async()
            self._navigating = False
            self._goal_handle = None

        if self._working:
            self._working = False
