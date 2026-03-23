from giraffe_robot.state import RobotState


class Reporter:
    def __init__(self, state: RobotState, logger):
        self._state  = state
        self._logger = logger

    def report_result(self, node_id: str, result: int):
        # 노드 처리 결과 → state 기록 → 다음 CartStatus 전송 시 FMS로 전달
        self._state.last_processed_node_id = node_id
        self._state.last_action_result     = result
        self._logger.info(f'[State] last_node={node_id}  result={result}')

    def report_state(self, cart_state: int):
        # 로봇 상태 변화 → state 기록
        self._state.cart_state = cart_state
        self._logger.info(f'[State] cart_state → {cart_state}')
