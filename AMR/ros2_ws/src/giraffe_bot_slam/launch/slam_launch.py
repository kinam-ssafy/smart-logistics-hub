"""
Giraffe Bot SLAM Launch File

사용법:
  ros2 launch giraffe_bot_slam slam_launch.py
  ros2 launch giraffe_bot_slam slam_launch.py use_merged_scan:=true
  ros2 launch giraffe_bot_slam slam_launch.py robot_ns:=robot_02
  ros2 launch giraffe_bot_slam slam_launch.py use_rviz:=false
"""

import os
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, OpaqueFunction
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from ament_index_python.packages import get_package_share_directory


def generate_launch_description():
    return LaunchDescription([
        DeclareLaunchArgument("robot_ns", default_value="robot_01",
                              description="Robot namespace"),
        DeclareLaunchArgument("use_merged_scan", default_value="false",
                              description="Merge front+rear 2D LiDAR scans"),
        DeclareLaunchArgument("use_rviz", default_value="true",
                              description="Launch RViz2"),
        OpaqueFunction(function=launch_setup),
    ])


def launch_setup(context):
    robot_ns = LaunchConfiguration("robot_ns").perform(context)
    use_merged = LaunchConfiguration("use_merged_scan").perform(context).lower() == "true"
    use_rviz = LaunchConfiguration("use_rviz").perform(context).lower() == "true"

    pkg_dir = get_package_share_directory("giraffe_bot_slam")
    slam_params = os.path.join(pkg_dir, "config", "slam_toolbox_params.yaml")
    rviz_config = os.path.join(pkg_dir, "rviz", "slam_view.rviz")

    nodes = []

    # 1. Fake Odometry Publisher (odom → base_link)
    nodes.append(
        Node(
            package="giraffe_bot_slam",
            executable="fake_odom_publisher.py",
            name="fake_odom_publisher",
            output="screen",
            parameters=[{"robot_namespace": robot_ns}],
        )
    )

    # 2. Scan Merger (선택)
    if use_merged:
        nodes.append(
            Node(
                package="giraffe_bot_slam",
                executable="merge_scans.py",
                name="scan_merger",
                output="screen",
                parameters=[{"robot_namespace": robot_ns}],
            )
        )

    # 3. slam_toolbox (Online Async)
    scan_topic = (f"/{robot_ns}/scan_merged" if use_merged
                  else f"/{robot_ns}/lidar2d_f/scan")

    nodes.append(
        Node(
            package="slam_toolbox",
            executable="async_slam_toolbox_node",
            name="slam_toolbox",
            output="screen",
            parameters=[
                slam_params,
                {
                    "scan_topic": scan_topic,
                    "base_frame": f"{robot_ns}/base_link",
                    "odom_frame": "odom",
                    "map_frame": "map",
                },
            ],
        )
    )

    # 4. RViz2
    if use_rviz:
        nodes.append(
            Node(
                package="rviz2",
                executable="rviz2",
                name="rviz2",
                arguments=["-d", rviz_config],
                output="screen",
                additional_env={"LIBGL_ALWAYS_SOFTWARE": "1"},
            )
        )

    return nodes
