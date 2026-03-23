#!/usr/bin/env python3
"""
Initial Pose Setter
===================
AMCL에 초기 위치를 설정하는 유틸리티.
로봇이 맵 위에서 자신의 시작 위치를 알려줍니다.

사용법:
  # 원점 (0,0) 기본
  ros2 run giraffe_nav2 initial_pose_setter

  # 특정 위치 지정
  ros2 run giraffe_nav2 initial_pose_setter -- --x 2.0 --y 1.5 --yaw 1.57
"""

import rclpy
from rclpy.node import Node
from geometry_msgs.msg import PoseWithCovarianceStamped

import argparse
import math
import time
import sys


class InitialPoseSetter(Node):
    def __init__(self, x, y, yaw):
        super().__init__('initial_pose_setter')
        self.pub = self.create_publisher(
            PoseWithCovarianceStamped,
            '/initialpose',
            10
        )
        self.x = x
        self.y = y
        self.yaw = yaw

    def publish_pose(self):
        msg = PoseWithCovarianceStamped()
        msg.header.frame_id = 'map'
        msg.header.stamp = self.get_clock().now().to_msg()

        msg.pose.pose.position.x = self.x
        msg.pose.pose.position.y = self.y
        msg.pose.pose.position.z = 0.0
        msg.pose.pose.orientation.z = math.sin(self.yaw / 2.0)
        msg.pose.pose.orientation.w = math.cos(self.yaw / 2.0)

        # 초기 위치 불확실성 covariance
        msg.pose.covariance = [0.0] * 36
        msg.pose.covariance[0] = 0.25   # x variance
        msg.pose.covariance[7] = 0.25   # y variance
        msg.pose.covariance[35] = 0.07  # yaw variance

        # AMCL이 준비될 때까지 여러 번 발행
        self.get_logger().info(
            f'Setting initial pose: ({self.x:.2f}, {self.y:.2f}, '
            f'yaw={self.yaw:.2f} rad / {math.degrees(self.yaw):.1f}°)'
        )

        for i in range(5):
            self.pub.publish(msg)
            time.sleep(0.5)

        self.get_logger().info('Initial pose published!')


def main():
    parser = argparse.ArgumentParser(description='Set initial pose for AMCL')
    parser.add_argument('--x', type=float, default=0.0, help='Initial X')
    parser.add_argument('--y', type=float, default=0.0, help='Initial Y')
    parser.add_argument('--yaw', type=float, default=0.0, help='Initial yaw (rad)')
    args, _ = parser.parse_known_args()

    rclpy.init()
    node = InitialPoseSetter(args.x, args.y, args.yaw)
    node.publish_pose()
    node.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
