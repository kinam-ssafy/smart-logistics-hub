from giraffe_robot.state import RobotState


class Reporter:
    def __init__(self, state: RobotState):
        self._state = state

    def report_result(self, node_id: str, result: int):
        # 노드 처리 결과 기록 (회피 완료 / 작업 실패 등)
        # 다음 CartStatus 전송 시 FMS로 전달 → FMS가 재지시 여부 판단
        self._state.last_processed_node_id = node_id
        self._state.last_action_result     = result

    def report_state(self, cart_state: int):
        # 로봇 상태 변화 기록 (AVOIDING / ERROR 등)
        self._state.cart_state = cart_state
