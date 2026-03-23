#!/usr/bin/env python3
"""
Fake Odometry Publisher for Giraffe Bot

Unity에서 odom 프레임을 발행하지 않으므로,
odom → base_link TF를 identity로 발행한다.
slam_toolbox가 map → odom 보정을 담당한다.

사용법:
  ros2 run giraffe_bot_slam fake_odom_publisher.py
  ros2 run giraffe_bot_slam fake_odom_publisher.py --robot-ns robot_02
"""

import rclpy
from rclpy.node import Node
from geometry_msgs.msg import TransformStamped
from nav_msgs.msg import Odometry
from tf2_ros import TransformBroadcaster
import sys


class FakeOdomPublisher(Node):
    def __init__(self, robot_ns: str = "robot_01"):
        super().__init__("fake_odom_publisher")

        self.declare_parameter("robot_namespace", robot_ns)
        robot_ns = self.get_parameter("robot_namespace").get_parameter_value().string_value

        self.base_frame = f"{robot_ns}/base_link"
        self.tf_broadcaster = TransformBroadcaster(self)

        self.odom_pub = self.create_publisher(
            Odometry, f"/{robot_ns}/odom", 10
        )

        # 50Hz — Unity TF 발행 주기와 동일
        self.timer = self.create_timer(0.02, self.publish_odom)

        self.get_logger().info(
            f"Fake odom publisher started: odom -> {self.base_frame} (identity TF)"
        )

    def publish_odom(self):
        now = self.get_clock().now().to_msg()

        # odom → base_link identity transform
        t = TransformStamped()
        t.header.stamp = now
        t.header.frame_id = "odom"
        t.child_frame_id = self.base_frame
        t.transform.rotation.w = 1.0
        self.tf_broadcaster.sendTransform(t)

        # Odometry message
        odom_msg = Odometry()
        odom_msg.header.stamp = now
        odom_msg.header.frame_id = "odom"
        odom_msg.child_frame_id = self.base_frame
        odom_msg.pose.pose.orientation.w = 1.0
        # 공분산: 높은 불확실성 (slam_toolbox가 보정)
        odom_msg.pose.covariance[0] = 0.1   # x
        odom_msg.pose.covariance[7] = 0.1   # y
        odom_msg.pose.covariance[35] = 0.05  # yaw
        self.odom_pub.publish(odom_msg)


def main(args=None):
    rclpy.init(args=args)
    
    robot_ns = "robot_01"
    argv = sys.argv if args is None else args
    for i, arg in enumerate(argv):
        if arg == "--robot-ns" and i + 1 < len(argv):
            robot_ns = argv[i + 1]

    node = FakeOdomPublisher(robot_ns=robot_ns)
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
