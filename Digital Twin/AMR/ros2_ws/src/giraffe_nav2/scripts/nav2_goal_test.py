#!/usr/bin/env python3
"""
Nav2 Goal Test Script
=====================
FMS 없이 Nav2 자율 주행을 직접 테스트하는 유틸리티.

사용법:
  # 단일 목표 지점
  ros2 run giraffe_nav2 nav2_goal_test -- --x 5.0 --y 3.0

  # 여러 waypoint 순차 이동
  ros2 run giraffe_nav2 nav2_goal_test -- --waypoints "1.0,2.0;3.0,4.0;5.0,1.0"
"""

import rclpy
from rclpy.node import Node
from rclpy.action import ActionClient
from nav2_msgs.action import NavigateToPose
from geometry_msgs.msg import PoseStamped
from action_msgs.msg import GoalStatus

import argparse
import math
import sys
import time


class Nav2GoalTest(Node):
    def __init__(self, waypoints):
        super().__init__('nav2_goal_test')
        self.nav_client = ActionClient(self, NavigateToPose, 'navigate_to_pose')
        self.waypoints = waypoints

    def run(self):
        self.get_logger().info('Waiting for Nav2 action server...')
        if not self.nav_client.wait_for_server(timeout_sec=30.0):
            self.get_logger().error('Nav2 server not available!')
            return

        for i, (x, y) in enumerate(self.waypoints):
            self.get_logger().info(
                f'[{i+1}/{len(self.waypoints)}] '
                f'Navigating to ({x:.2f}, {y:.2f})'
            )
            success = self.send_goal(x, y)

            if success:
                self.get_logger().info(f'  ✅ Arrived at ({x:.2f}, {y:.2f})')
            else:
                self.get_logger().error(f'  ❌ Failed to reach ({x:.2f}, {y:.2f})')
                break

            time.sleep(1.0)  # 노드 간 잠깐 대기

        self.get_logger().info('Test complete!')

    def send_goal(self, x, y, yaw=0.0):
        goal = NavigateToPose.Goal()
        goal.pose = PoseStamped()
        goal.pose.header.frame_id = 'map'
        goal.pose.header.stamp = self.get_clock().now().to_msg()
        goal.pose.pose.position.x = x
        goal.pose.pose.position.y = y
        goal.pose.pose.orientation.z = math.sin(yaw / 2.0)
        goal.pose.pose.orientation.w = math.cos(yaw / 2.0)

        future = self.nav_client.send_goal_async(
            goal, feedback_callback=self.feedback_cb
        )
        rclpy.spin_until_future_complete(self, future, timeout_sec=10.0)

        goal_handle = future.result()
        if not goal_handle or not goal_handle.accepted:
            return False

        result_future = goal_handle.get_result_async()
        rclpy.spin_until_future_complete(self, result_future, timeout_sec=120.0)

        if result_future.result() is None:
            goal_handle.cancel_goal_async()
            return False

        return result_future.result().status == GoalStatus.STATUS_SUCCEEDED

    def feedback_cb(self, feedback_msg):
        remaining = feedback_msg.feedback.distance_remaining
        if not hasattr(self, '_last_log') or time.time() - self._last_log > 2.0:
            self._last_log = time.time()
            self.get_logger().info(f'  Distance remaining: {remaining:.2f}m')


def main():
    parser = argparse.ArgumentParser(description='Nav2 Goal Test')
    parser.add_argument('--x', type=float, help='Target X coordinate')
    parser.add_argument('--y', type=float, help='Target Y coordinate')
    parser.add_argument(
        '--waypoints', type=str,
        help='Semicolon-separated waypoints: "x1,y1;x2,y2;..."'
    )
    # ROS2 args 제거
    args, _ = parser.parse_known_args()

    waypoints = []
    if args.waypoints:
        for wp in args.waypoints.split(';'):
            parts = wp.strip().split(',')
            if len(parts) == 2:
                waypoints.append((float(parts[0]), float(parts[1])))
    elif args.x is not None and args.y is not None:
        waypoints.append((args.x, args.y))
    else:
        print('Usage: nav2_goal_test --x 5.0 --y 3.0')
        print('   or: nav2_goal_test --waypoints "1,2;3,4;5,1"')
        sys.exit(1)

    rclpy.init()
    node = Nav2GoalTest(waypoints)
    node.run()
    node.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
