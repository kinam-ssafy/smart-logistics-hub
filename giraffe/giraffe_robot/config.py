from dataclasses import dataclass
from rclpy.node import Node


@dataclass
class RobotConfig:
    cart_id:     int
    fms_address: str

    @staticmethod
    def from_node(node: Node) -> 'RobotConfig':
        # ROS2 파라미터 선언 및 읽기
        node.declare_parameter('cart_id', 0)
        node.declare_parameter('fms_address', 'localhost:50051')

        cart_id     = node.get_parameter('cart_id').get_parameter_value().integer_value
        fms_address = node.get_parameter('fms_address').get_parameter_value().string_value

        # 유효성 검사
        if cart_id == 0:
            node.get_logger().error('cart_id is not set! Use --ros-args -p cart_id:=N')
            raise RuntimeError('cart_id required')

        return RobotConfig(cart_id=cart_id, fms_address=fms_address)
