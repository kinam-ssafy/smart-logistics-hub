import math

from rclpy.node import Node
from rclpy.action import ActionClient
from action_msgs.msg import GoalStatus
from nav2_msgs.action import NavigateToPose
from geometry_msgs.msg import PoseStamped

from giraffe_robot.state import RobotState
from giraffe_robot.mission_state import MissionState
from giraffe_robot.constants import CartState, ActionType, ActionResult
from giraffe_robot.fms.command.reporter import Reporter


class Navigator:
    """MissionState의 노드를 순회하며 Nav2로 이동하고, 상태를 업데이트한다."""

    # 시뮬레이션에서 PICKUP/DROPOFF 등 작업 소요 시간 (초)
    WORK_DURATION = 3.0

    def __init__(self, node: Node, state: RobotState, mission_state: MissionState, reporter: Reporter):
        self._node = node
        self._state = state
        self._mission = mission_state
        self._reporter = reporter
        self._logger = node.get_logger()

        # Nav2 action client (절대 경로 — Nav2는 네임스페이스 없이 실행됨)
        self._nav_client = ActionClient(node, NavigateToPose, '/navigate_to_pose')

        # 내부 상태
        self._goal_handle = None   # 현재 활성 Nav2 goal
        self._navigating = False   # Nav2 goal 진행 중 여부
        self._working = False      # 작업(PICKUP 등) 진행 중 여부
        self._work_timer = None    # 작업 완료 타이머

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

        # 새 노드로 이동 시작
        self._send_nav_goal(node)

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

        action = node.action

        if action == ActionType.NONE:
            # 단순 통과 지점 → 즉시 성공 처리
            self._complete_node(ActionResult.SUCCESS)
        else:
            # PICKUP, DROPOFF, CHARGE 등 → 작업 수행
            self._reporter.report_state(CartState.WORKING)
            self._working = True
            self._logger.info(
                f'[Navigator] 작업 시작 node={node.node_id} action={action} '
                f'({self.WORK_DURATION}초 소요)'
            )
            self._work_timer = self._node.create_timer(
                self.WORK_DURATION, self._on_work_done, callback_group=None
            )

    def _on_work_done(self):
        # 일회성 타이머이므로 즉시 해제
        if self._work_timer is not None:
            self._work_timer.cancel()
            self._node.destroy_timer(self._work_timer)
            self._work_timer = None

        self._working = False

        node = self._mission.current_node()
        if node is None:
            return

        self._logger.info(f'[Navigator] 작업 완료 node={node.node_id}')
        self._complete_node(ActionResult.SUCCESS)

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
            if self._work_timer is not None:
                self._work_timer.cancel()
                self._node.destroy_timer(self._work_timer)
                self._work_timer = None
            self._working = False
