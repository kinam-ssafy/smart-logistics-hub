from dataclasses import dataclass

from giraffe_robot.constants import CartState, ActionResult


@dataclass
class RobotState:
    # 위치
    x:   float = 0.0
    y:   float = 0.0
    yaw: float = 0.0

    # 하드웨어
    battery: float = 100.0

    # 카트 상태
    cart_state: int = CartState.IDLE

    # 미션 진행
    current_mission_id:     str = ''
    last_processed_node_id: str = ''
    last_action_result:     int = ActionResult.UNKNOWN
