from google.protobuf.timestamp_pb2 import Timestamp

from giraffe_robot.generated import fms_pb2
from giraffe_robot.state import RobotState


def build_cart_status(cart_id: int, state: RobotState, timestamp_sec: int, timestamp_nanosec: int) -> fms_pb2.CartStatus:
    # RobotState(내부 상태)를 proto CartStatus 메시지로 변환
    # 이 메시지가 gRPC 스트림을 통해 FMS로 전송됨
    return fms_pb2.CartStatus(
        cart_id=cart_id,
        x=state.x,
        y=state.y,
        yaw=state.yaw,
        state=state.cart_state,
        battery_level=state.battery,
        current_mission_id=state.current_mission_id,
        last_processed_node_id=state.last_processed_node_id,
        last_action_result=state.last_action_result,
        timestamp=Timestamp(seconds=timestamp_sec, nanos=timestamp_nanosec),
    )
