#!/usr/bin/env python3
"""
Initial Pose Setter
===================
AMCL에 초기 위치를 설정하는 유틸리티.
로봇이 맵 위에서 자신의 시작 위치를 알려줍니다.

사용법:
  # 충전 구역 자동 계산 (cart_id 기반)
  ros2 run giraffe_nav2 initial_pose_setter -- --ns robot_01 --cart-id 1

  # 특정 위치 수동 지정
  ros2 run giraffe_nav2 initial_pose_setter -- --ns robot_02 --x 2.0 --y 1.5 --yaw 1.57

충전 구역 좌표 공식 (server/data/ros_waypoints.json 기반):
  SLAM 맵 프레임: ros_x = unity_z + 65.32, ros_y = -(unity_x + 148.77)
  row = (cart_id - 1) // 10
  col = (cart_id - 1) % 10
  ros_x = 11.572 + row * 5.5
  ros_y = -5.762 - col * 4.0
"""

import rclpy
from rclpy.node import Node
from geometry_msgs.msg import PoseWithCovarianceStamped

import argparse
import math
import time


# 충전 구역 좌표 공식 상수 (server/data/ros_waypoints.json SLAM 맵 프레임 기준)
# 변환 공식: ros_x = unity_z + 65.32, ros_y = -(unity_x + 148.77)
# row 방향: ros_x 증가 (5.5m 간격), col 방향: ros_y 감소 (4.0m 간격)
CHARGE_BASE_X = 11.572
CHARGE_STEP_X = 5.5       # row 간격 (ros_x 방향)
CHARGE_COLS = 10
CHARGE_BASE_Y = -5.762
CHARGE_STEP_Y = -4.0      # col 간격 (ros_y 방향, 감소)


def charging_zone_pose(cart_id: int) -> tuple:
    """cart_id(1~50)로부터 충전 구역 SLAM 맵 프레임 좌표를 계산한다."""
    if cart_id < 1 or cart_id > 50:
        raise ValueError(f'cart_id는 1~50 범위여야 합니다 (입력: {cart_id})')
    idx = cart_id - 1
    col = idx % CHARGE_COLS
    row = idx // CHARGE_COLS
    ros_x = CHARGE_BASE_X + row * CHARGE_STEP_X
    ros_y = CHARGE_BASE_Y + col * CHARGE_STEP_Y
    return ros_x, ros_y


class InitialPoseSetter(Node):
    def __init__(self, x, y, yaw, namespace=''):
        super().__init__('initial_pose_setter')

        # 네임스페이스에 맞는 토픽으로 발행
        topic = f'/{namespace}/initialpose' if namespace else '/initialpose'
        self.pub = self.create_publisher(
            PoseWithCovarianceStamped,
            topic,
            10
        )
        self.x = x
        self.y = y
        self.yaw = yaw
        self._topic = topic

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

        self.get_logger().info(
            f'Setting initial pose on {self._topic}: '
            f'({self.x:.2f}, {self.y:.2f}, yaw={self.yaw:.2f} rad)')

        # AMCL이 준비될 때까지 여러 번 발행
        for i in range(5):
            self.pub.publish(msg)
            time.sleep(0.5)

        self.get_logger().info('Initial pose published!')


def main():
    parser = argparse.ArgumentParser(description='Set initial pose for AMCL')
    parser.add_argument('--ns', type=str, default='',
                        help='Robot namespace (e.g., robot_01)')
    parser.add_argument('--cart-id', type=int, default=0,
                        help='Cart ID (1~50) — 충전 구역 좌표 자동 계산')
    parser.add_argument('--x', type=float, default=None, help='Initial X')
    parser.add_argument('--y', type=float, default=None, help='Initial Y')
    parser.add_argument('--yaw', type=float, default=0.0, help='Initial yaw (rad)')
    args, _ = parser.parse_known_args()

    # cart_id가 주어지면 충전 구역 좌표 자동 계산
    if args.cart_id > 0:
        x, y = charging_zone_pose(args.cart_id)
    elif args.x is not None and args.y is not None:
        x, y = args.x, args.y
    else:
        x, y = 0.0, 0.0

    rclpy.init()
    node = InitialPoseSetter(x, y, args.yaw, namespace=args.ns)
    node.publish_pose()
    node.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
