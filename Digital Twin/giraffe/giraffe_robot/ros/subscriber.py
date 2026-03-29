import math

from rclpy.node import Node
from nav_msgs.msg import Odometry

from giraffe_robot.state import RobotState


class OdomSubscriber:
    """odom 토픽을 직접 구독하여 RobotState 위치를 갱신한다.

    Nav2/AMCL 없이 Unity OdomPublisher가 발행하는 odom 좌표를
    그대로 사용한다. (Unity 원점 기준 = map 기준)
    """

    def __init__(self, node: Node, state: RobotState):
        self._state = state
        self._logger = node.get_logger()
        self._received = False

        # odom 토픽 구독 (상대 경로 → /robot_XX/odom)
        node.create_subscription(Odometry, 'odom', self._on_odom, 10)

        ns = node.get_namespace().strip('/')
        self._logger.info(f'[OdomSub] odom 토픽 구독 시작: /{ns}/odom')

    def _on_odom(self, msg: Odometry):
        pos = msg.pose.pose.position
        self._state.x = pos.x
        self._state.y = pos.y

        # quaternion → yaw
        q = msg.pose.pose.orientation
        siny_cosp = 2.0 * (q.w * q.z + q.x * q.y)
        cosy_cosp = 1.0 - 2.0 * (q.y * q.y + q.z * q.z)
        self._state.yaw = math.atan2(siny_cosp, cosy_cosp)

        if not self._received:
            self._received = True
            self._logger.info(
                f'[OdomSub] odom 수신 시작 — '
                f'위치: ({self._state.x:.2f}, {self._state.y:.2f})')
