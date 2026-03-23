from rclpy.node import Node
from nav_msgs.msg import Odometry

from giraffe_robot.state import RobotState

import math


class OdomSubscriber:
    """Unity ROS2OdomPublisher가 발행하는 /odom을 구독하여 RobotState 위치를 갱신한다."""

    def __init__(self, node: Node, state: RobotState):
        self._state = state
        self._logger = node.get_logger()

        ns = node.get_namespace().strip('/')
        topic = f'/{ns}/odom' if ns else '/odom'

        node.create_subscription(Odometry, topic, self._on_odom, 10)
        self._logger.info(f'[OdomSub] 구독 시작: {topic}')

    def _on_odom(self, msg: Odometry):
        self._state.x = msg.pose.pose.position.x
        self._state.y = msg.pose.pose.position.y

        # quaternion → yaw
        q = msg.pose.pose.orientation
        siny_cosp = 2.0 * (q.w * q.z + q.x * q.y)
        cosy_cosp = 1.0 - 2.0 * (q.y * q.y + q.z * q.z)
        self._state.yaw = math.atan2(siny_cosp, cosy_cosp)
