#!/usr/bin/env python3
"""
2D LaserScan Merger for Giraffe Bot

전면(270°) + 후면(270°) SICK TiM781 스캔을 병합하여
base_link 기준 단일 360° LaserScan을 생성합니다.

원리:
1. 각 LiDAR 스캔의 레이를 TF로 base_link 좌표계로 변환
2. 360° 빈에 투영, 각 빈에서 최소 거리 선택
3. 병합된 LaserScan 발행
"""

import rclpy
from rclpy.node import Node
from sensor_msgs.msg import LaserScan
from tf2_ros import Buffer, TransformListener
import numpy as np
import math
import threading


class ScanMerger(Node):
    def __init__(self):
        super().__init__('scan_merger')

        self.declare_parameter('robot_namespace', 'robot_01')
        self.declare_parameter('output_frame', '')
        self.declare_parameter('output_topic', 'merged_scan')
        self.declare_parameter('angle_min', -math.pi)
        self.declare_parameter('angle_max', math.pi)
        self.declare_parameter('angle_increment', 0.00576)  # ~0.33°
        self.declare_parameter('range_min', 0.05)
        self.declare_parameter('range_max', 25.0)
        self.declare_parameter('publish_rate', 15.0)

        self.ns = self.get_parameter('robot_namespace').value
        self.angle_min_val = self.get_parameter('angle_min').value
        self.angle_max_val = self.get_parameter('angle_max').value
        self.angle_inc = self.get_parameter('angle_increment').value
        self.range_min_val = self.get_parameter('range_min').value
        self.range_max_val = self.get_parameter('range_max').value
        rate = self.get_parameter('publish_rate').value

        output_frame = self.get_parameter('output_frame').value
        self.output_frame = output_frame if output_frame else f'{self.ns}/base_link'

        output_topic = self.get_parameter('output_topic').value
        self.num_bins = int((self.angle_max_val - self.angle_min_val) / self.angle_inc)

        # TF
        self.tf_buffer = Buffer()
        self.tf_listener = TransformListener(self.tf_buffer, self)

        # Scan storage
        self.front_scan = None
        self.rear_scan = None
        self.lock = threading.Lock()

        self.sub_front = self.create_subscription(
            LaserScan, f'/{self.ns}/lidar2d_f/scan',
            self.front_cb, 10)
        self.sub_rear = self.create_subscription(
            LaserScan, f'/{self.ns}/lidar2d_r/scan',
            self.rear_cb, 10)

        self.pub = self.create_publisher(
            LaserScan, f'/{self.ns}/{output_topic}', 10)

        self.timer = self.create_timer(1.0 / rate, self.merge_and_publish)

        self.get_logger().info(
            f'Scan merger: /{self.ns}/lidar2d_{{f,r}}/scan → '
            f'/{self.ns}/{output_topic} (frame: {self.output_frame})')

    def front_cb(self, msg):
        with self.lock:
            self.front_scan = msg

    def rear_cb(self, msg):
        with self.lock:
            self.rear_scan = msg

    def transform_scan(self, scan_msg):
        """스캔 레이를 base_link 좌표로 변환 → (angles, ranges)"""
        src = scan_msg.header.frame_id
        try:
            tf = self.tf_buffer.lookup_transform(
                self.output_frame, src,
                rclpy.time.Time(),
                timeout=rclpy.duration.Duration(seconds=0.1))
        except Exception as e:
            self.get_logger().debug(f'TF fail ({src}): {e}')
            return None, None

        tx = tf.transform.translation.x
        ty = tf.transform.translation.y
        q = tf.transform.rotation
        yaw = math.atan2(
            2.0 * (q.w * q.z + q.x * q.y),
            1.0 - 2.0 * (q.y * q.y + q.z * q.z))

        ranges = np.array(scan_msg.ranges)
        n = len(ranges)
        angles = np.linspace(
            scan_msg.angle_min,
            scan_msg.angle_min + scan_msg.angle_increment * (n - 1), n)

        valid = (np.isfinite(ranges)
                 & (ranges >= scan_msg.range_min)
                 & (ranges <= scan_msg.range_max))
        if not np.any(valid):
            return np.array([]), np.array([])

        r = ranges[valid]
        a = angles[valid]

        x_s = r * np.cos(a)
        y_s = r * np.sin(a)
        cos_y, sin_y = math.cos(yaw), math.sin(yaw)
        x_b = cos_y * x_s - sin_y * y_s + tx
        y_b = sin_y * x_s + cos_y * y_s + ty

        return np.arctan2(y_b, x_b), np.sqrt(x_b**2 + y_b**2)

    def merge_and_publish(self):
        with self.lock:
            front = self.front_scan
            rear = self.rear_scan

        if front is None and rear is None:
            return

        merged = np.full(self.num_bins, float('inf'))

        for scan in [front, rear]:
            if scan is None:
                continue
            angles, ranges = self.transform_scan(scan)
            if angles is None or len(angles) == 0:
                continue

            idx = ((angles - self.angle_min_val) / self.angle_inc).astype(int)
            ok = ((idx >= 0) & (idx < self.num_bins)
                  & (ranges >= self.range_min_val)
                  & (ranges <= self.range_max_val))
            for i, r in zip(idx[ok], ranges[ok]):
                if r < merged[i]:
                    merged[i] = r

        merged[np.isinf(merged)] = 0.0

        msg = LaserScan()
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.header.frame_id = self.output_frame
        msg.angle_min = self.angle_min_val
        msg.angle_max = self.angle_max_val
        msg.angle_increment = self.angle_inc
        msg.time_increment = 0.0
        msg.scan_time = 1.0 / 15.0
        msg.range_min = self.range_min_val
        msg.range_max = self.range_max_val
        msg.ranges = merged.tolist()
        msg.intensities = []
        self.pub.publish(msg)


def main(args=None):
    rclpy.init(args=args)
    node = ScanMerger()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
