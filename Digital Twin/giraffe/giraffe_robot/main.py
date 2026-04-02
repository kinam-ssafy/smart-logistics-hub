import rclpy
from rclpy.node import Node
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.executors import MultiThreadedExecutor

from giraffe_robot.config import RobotConfig
from giraffe_robot.state import RobotState
from giraffe_robot.mission_state import MissionState
from giraffe_robot.fms.command.handler import CommandHandler
from giraffe_robot.fms.grpc.config import GrpcConfig
from giraffe_robot.fms.grpc.connection import GrpcConnection
from giraffe_robot.fms.grpc.builder import build_cart_status
from giraffe_robot.ros.subscriber import OdomSubscriber
from giraffe_robot.ros.navigator import Navigator


class GiraffeRobot(Node):
    def __init__(self):
        super().__init__('giraffe_robot')

        cfg = RobotConfig.from_node(self)

        # 전역 상태 객체 (모든 컴포넌트가 공유)
        self._cfg           = cfg
        self._state         = RobotState()    # 로봇 상태 (FMS로 전송)
        self._mission_state = MissionState()  # 미션 실행 상태 (FMS로부터 수신)

        self._handler = CommandHandler(self._state, self._mission_state, self.get_logger())
        self._grpc    = GrpcConnection(GrpcConfig.from_env(), self._handler.on_command, self.get_logger())

        # 서비스 콜용 콜백 그룹 (블로킹 서비스 호출이 타이머를 막지 않도록)
        self._srv_cb_group = ReentrantCallbackGroup()

        # ROS2 구독/Nav2 연동
        self._odom_sub  = OdomSubscriber(self, self._state)
        self._navigator = Navigator(
            self, self._state, self._mission_state,
            self._handler.reporter, self._srv_cb_group)

        self.create_timer(0.1, self._send_status)
        self.create_timer(3.0, self._log_state)   # 3초마다 상태 요약 출력

        self.get_logger().info(f'GiraffeRobot started  cart_id={cfg.cart_id}  ns={self.get_namespace()}')

    def _send_status(self):
        now = self.get_clock().now().to_msg()
        self._grpc.send(build_cart_status(self._cfg.cart_id, self._state, now.sec, now.nanosec))

    def _log_state(self):
        # 3초마다 RobotState / MissionState 요약 출력
        s = self._state
        m = self._mission_state
        self.get_logger().info(
            f'[State] x={s.x:.2f} y={s.y:.2f} yaw={s.yaw:.2f} '
            f'battery={s.battery:.1f} cart_state={s.cart_state}'
        )
        cur = m.current_node()
        if cur:
            self.get_logger().info(
                f'[MissionState] mission={m.mission_id} '
                f'node={m.node_index + 1}/{len(m.nodes)} '
                f'dest=({cur.target_x:.2f}, {cur.target_y:.2f}) '
                f'action={cur.action} estop={m.estop}'
            )
        else:
            self.get_logger().info(
                f'[MissionState] mission={m.mission_id or "none"} '
                f'node={m.node_index}/{len(m.nodes)} (완료/대기) estop={m.estop}'
            )


def main():
    import sys
    rclpy.init(args=sys.argv)
    node = GiraffeRobot()
    executor = MultiThreadedExecutor(num_threads=4)
    executor.add_node(node)
    try:
        executor.spin()
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
