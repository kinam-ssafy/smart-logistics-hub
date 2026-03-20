#!/usr/bin/env python3
"""
Odom → TF Broadcaster
Subscribe to /robot_01/odom (nav_msgs/Odometry) and broadcast
robot_01/odom → robot_01/base_link TF transform.
"""
import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy, DurabilityPolicy
from nav_msgs.msg import Odometry
from tf2_ros import TransformBroadcaster
from geometry_msgs.msg import TransformStamped


class OdomToTF(Node):
    def __init__(self):
        super().__init__('odom_to_tf')
        self.declare_parameter('odom_topic', '/robot_01/odom')
        odom_topic = self.get_parameter('odom_topic').value

        self.tf_broadcaster = TransformBroadcaster(self)

        qos = QoSProfile(
            reliability=ReliabilityPolicy.RELIABLE,
            durability=DurabilityPolicy.VOLATILE,
            depth=10,
        )
        self.sub = self.create_subscription(
            Odometry, odom_topic, self.odom_cb, qos)
        self.get_logger().info(f'OdomToTF: subscribing to {odom_topic}')

    def odom_cb(self, msg: Odometry):
        t = TransformStamped()
        t.header = msg.header                     # frame_id = robot_01/odom
        t.child_frame_id = msg.child_frame_id     # = robot_01/base_link
        t.transform.translation.x = msg.pose.pose.position.x
        t.transform.translation.y = msg.pose.pose.position.y
        t.transform.translation.z = msg.pose.pose.position.z
        t.transform.rotation = msg.pose.pose.orientation
        self.tf_broadcaster.sendTransform(t)


def main():
    rclpy.init()
    node = OdomToTF()
    rclpy.spin(node)
    node.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
