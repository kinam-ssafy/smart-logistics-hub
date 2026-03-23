"""
GiraffeBot Nav2 Launch File — Multi-Robot Support
==================================================
robot_namespace 인자로 로봇별 Nav2 스택을 독립 실행.
RewrittenYaml로 params 내 'robot_01'을 실제 네임스페이스로 치환.

사용법:
  # 단일 로봇 (기본)
  ros2 launch giraffe_nav2 giraffe_nav2.launch.py

  # 특정 로봇
  ros2 launch giraffe_nav2 giraffe_nav2.launch.py robot_namespace:=robot_02

  # RViz 포함
  ros2 launch giraffe_nav2 giraffe_nav2.launch.py use_rviz:=true
"""

import os
from launch import LaunchDescription
from launch.actions import (
    DeclareLaunchArgument,
    GroupAction,
)
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node, PushRosNamespace
from nav2_common.launch import RewrittenYaml


def generate_launch_description():
    pkg_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    # === Launch Arguments ===
    map_arg = DeclareLaunchArgument(
        'map',
        default_value=os.path.expanduser('~/maps/logistic_center_DT.yaml'),
        description='Full path to map yaml file'
    )
    params_arg = DeclareLaunchArgument(
        'params_file',
        default_value=os.path.join(pkg_dir, 'config', 'nav2_params.yaml'),
        description='Nav2 parameters file'
    )
    robot_ns_arg = DeclareLaunchArgument(
        'robot_namespace', default_value='robot_01',
        description='Robot namespace (robot_01, robot_02, ...)'
    )
    use_rviz_arg = DeclareLaunchArgument(
        'use_rviz', default_value='false',
        description='Launch RViz2'
    )

    # === Substitutions ===
    map_yaml = LaunchConfiguration('map')
    params_file = LaunchConfiguration('params_file')
    robot_ns = LaunchConfiguration('robot_namespace')
    use_rviz = LaunchConfiguration('use_rviz')

    # === RewrittenYaml: robot_01 → 실제 네임스페이스로 치환 ===
    param_substitutions = {'robot_01': robot_ns}
    rewritten_params = RewrittenYaml(
        source_file=params_file,
        root_key='',
        param_rewrites=param_substitutions,
        convert_types=True,
    )

    # === Lifecycle nodes ===
    lifecycle_nodes = [
        'map_server',
        'amcl',
        'controller_server',
        'planner_server',
        'behavior_server',
        'bt_navigator',
        'velocity_smoother',
    ]

    # === Nav2 노드 그룹 (네임스페이스 적용) ===
    nav2_nodes = GroupAction([
        PushRosNamespace(robot_ns),

        # 0. Odom → TF broadcaster
        Node(
            package='giraffe_nav2',
            executable='odom_to_tf',
            name='odom_to_tf',
            output='screen',
            parameters=[{'odom_topic': ['/', robot_ns, '/odom']}],
        ),

        # 1. Map Server
        Node(
            package='nav2_map_server',
            executable='map_server',
            name='map_server',
            output='screen',
            parameters=[rewritten_params, {'yaml_filename': map_yaml}],
        ),

        # 2. AMCL
        Node(
            package='nav2_amcl',
            executable='amcl',
            name='amcl',
            output='screen',
            parameters=[rewritten_params],
        ),

        # 3. Controller Server
        Node(
            package='nav2_controller',
            executable='controller_server',
            name='controller_server',
            output='screen',
            parameters=[rewritten_params],
            remappings=[
                ('cmd_vel', ['/', robot_ns, '/cmd_vel']),
                ('odom', ['/', robot_ns, '/odom']),
            ],
        ),

        # 4. Planner Server
        Node(
            package='nav2_planner',
            executable='planner_server',
            name='planner_server',
            output='screen',
            parameters=[rewritten_params],
        ),

        # 5. Behavior Server
        Node(
            package='nav2_behaviors',
            executable='behavior_server',
            name='behavior_server',
            output='screen',
            parameters=[rewritten_params],
            remappings=[
                ('cmd_vel', ['/', robot_ns, '/cmd_vel']),
            ],
        ),

        # 6. BT Navigator
        Node(
            package='nav2_bt_navigator',
            executable='bt_navigator',
            name='bt_navigator',
            output='screen',
            parameters=[rewritten_params],
        ),

        # 7. Velocity Smoother
        Node(
            package='nav2_velocity_smoother',
            executable='velocity_smoother',
            name='velocity_smoother',
            output='screen',
            parameters=[rewritten_params],
            remappings=[
                ('cmd_vel', ['/', robot_ns, '/cmd_vel']),
                ('cmd_vel_smoothed', ['/', robot_ns, '/cmd_vel']),
                ('odom', ['/', robot_ns, '/odom']),
            ],
        ),

        # 8. Lifecycle Manager
        Node(
            package='nav2_lifecycle_manager',
            executable='lifecycle_manager',
            name='lifecycle_manager_navigation',
            output='screen',
            parameters=[{
                'use_sim_time': False,
                'autostart': True,
                'node_names': lifecycle_nodes,
                'bond_timeout': 20.0,
                'attempt_respawn_reconnection': True,
                'bond_respawn_max_duration': 30.0,
            }],
        ),
    ])

    # === RViz2 (optional) ===
    rviz_node = Node(
        package='rviz2',
        executable='rviz2',
        name='rviz2',
        output='screen',
        arguments=['-d', os.path.join(pkg_dir, 'config', 'nav2_default.rviz')],
        condition=IfCondition(use_rviz),
    )

    return LaunchDescription([
        map_arg,
        params_arg,
        robot_ns_arg,
        use_rviz_arg,
        nav2_nodes,
        rviz_node,
    ])
