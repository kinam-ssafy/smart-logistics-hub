import rclpy
from rclpy.node import Node

from giraffe_robot.config import RobotConfig
from giraffe_robot.state import RobotState
from giraffe_robot.fms.command.handler import CommandHandler
from giraffe_robot.fms.grpc.config import GrpcConfig
from giraffe_robot.fms.grpc.connection import GrpcConnection
from giraffe_robot.fms.grpc.builder import build_cart_status


class GiraffeRobot(Node):
    def __init__(self):
        super().__init__('giraffe_robot')

        # 파라미터 읽기 + 검증
        cfg = RobotConfig.from_node(self)

        # 컴포넌트 조립 (state를 handler와 grpc가 공유)
        self._cfg     = cfg
        self._state   = RobotState()
        self._handler = CommandHandler(self._state, self.get_logger())
        self._grpc    = GrpcConnection(GrpcConfig.from_env(), self._handler.on_command, self.get_logger())

        # 10 Hz 타이머: state → CartStatus → FMS 전송
        self.create_timer(0.1, self._send_status)

        self.get_logger().info(f'GiraffeRobot started  cart_id={cfg.cart_id}  ns={self.get_namespace()}')

    def _send_status(self):
        # state를 proto CartStatus로 변환해 gRPC 송신 큐에 적재
        now = self.get_clock().now().to_msg()
        self._grpc.send(build_cart_status(self._cfg.cart_id, self._state, now.sec, now.nanosec))


def main(args=None):
    rclpy.init(args=args)
    node = GiraffeRobot()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
