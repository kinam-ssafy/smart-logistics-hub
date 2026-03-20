"""
GiraffeBot Nav2 + FMS Bridge Launch File
=========================================
"""

import os
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import (
    DeclareLaunchArgument,
    IncludeLaunchDescription,
    GroupAction,
    SetEnvironmentVariable,
)
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.actions import Node, SetRemap
from launch_ros.descriptions import ParameterFile


def generate_launch_description():
    # === Launch Arguments ===
    map_arg = DeclareLaunchArgument(
        'map',
        default_value=os.path.expanduser('~/maps/giraffe_map.yaml'),
        description='Full path to map yaml file'
    )

    params_arg = DeclareLaunchArgument(
        'params_file',
        default_value=os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            'config', 'nav2_params.yaml'
        ),
        description='Nav2 parameters file'
    )

    fms_server_arg = DeclareLaunchArgument(
        'fms_server',
        default_value='localhost:50051',
        description='FMS gRPC server address (host:port)'
    )

    cart_id_arg = DeclareLaunchArgument(
        'cart_id', default_value='1',
        description='Cart ID for FMS'
    )

    robot_ns_arg = DeclareLaunchArgument(
        'robot_namespace', default_value='robot_01',
        description='Robot namespace'
    )

    use_rviz_arg = DeclareLaunchArgument(
        'use_rviz', default_value='true',
        description='Launch RViz2'
    )

    autostart_arg = DeclareLaunchArgument(
        'autostart', default_value='true',
        description='Auto-start lifecycle nodes'
    )

    # === Substitutions ===
    map_yaml = LaunchConfiguration('map')
    params_file = LaunchConfiguration('params_file')
    fms_server = LaunchConfiguration('fms_server')
    cart_id = LaunchConfiguration('cart_id')
    robot_ns = LaunchConfiguration('robot_namespace')
    use_rviz = LaunchConfiguration('use_rviz')
    autostart = LaunchConfiguration('autostart')

    # === Lifecycle Manager ===
    lifecycle_nodes = [
        'map_server',
        'amcl',
        'controller_server',
        'planner_server',
        'behavior_server',
        'bt_navigator',
        'velocity_smoother',
    ]

    # === Nodes ===

    # 0. Odom to TF broadcaster (Unity does not publish odom->base_link TF)
    odom_to_tf_node = Node(
        package='giraffe_nav2',
        executable='odom_to_tf',
        name='odom_to_tf',
        output='screen',
        parameters=[{'odom_topic': '/robot_01/odom'}],
    )

    # 1. Map Server
    map_server_node = Node(
        package='nav2_map_server',
        executable='map_server',
        name='map_server',
        output='screen',
        parameters=[
            params_file,
            {'yaml_filename': map_yaml}
        ],
        remappings=[],
    )

    # 2. AMCL (Localization)
    amcl_node = Node(
        package='nav2_amcl',
        executable='amcl',
        name='amcl',
        output='screen',
        parameters=[params_file],
    )

    # 3. Controller Server
    controller_node = Node(
        package='nav2_controller',
        executable='controller_server',
        name='controller_server',
        output='screen',
        parameters=[params_file],
        remappings=[
            ('cmd_vel', '/robot_01/cmd_vel'),
            ('odom', '/robot_01/odom'),
        ]
    )

    # 4. Planner Server
    planner_node = Node(
        package='nav2_planner',
        executable='planner_server',
        name='planner_server',
        output='screen',
        parameters=[params_file],
    )

    # 5. Behavior Server (Recovery)
    behavior_node = Node(
        package='nav2_behaviors',
        executable='behavior_server',
        name='behavior_server',
        output='screen',
        parameters=[params_file],
        remappings=[
            ('cmd_vel', '/robot_01/cmd_vel'),
        ]
    )

    # 6. BT Navigator
    bt_navigator_node = Node(
        package='nav2_bt_navigator',
        executable='bt_navigator',
        name='bt_navigator',
        output='screen',
        parameters=[params_file],
    )

    # 7. Velocity Smoother
    velocity_smoother_node = Node(
        package='nav2_velocity_smoother',
        executable='velocity_smoother',
        name='velocity_smoother',
        output='screen',
        parameters=[params_file],
        remappings=[
            ('cmd_vel', '/robot_01/cmd_vel'),
            ('cmd_vel_smoothed', '/robot_01/cmd_vel'),
            ('odom', '/robot_01/odom'),
        ]
    )

    # 8. Lifecycle Manager
    lifecycle_manager_node = Node(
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
        }]
    )

    # 9. FMS-Nav2 Bridge
    fms_bridge_node = Node(
        package='giraffe_nav2',
        executable='fms_nav2_bridge',
        name='fms_nav2_bridge',
        output='screen',
        parameters=[{
            'cart_id': cart_id,
            'fms_server_address': fms_server,
            'robot_namespace': robot_ns,
            'status_publish_rate': 2.0,
            'coordinate_offset_x': 0.0,
            'coordinate_offset_y': 0.0,
            'coordinate_scale': 1.0,
            'grid_step_timeout': 30.0,
            'transient_wait_sec': 5.0,
            'transient_max_retries': 3,
            'costmap_blocked_threshold': 90,
            'retreat_on_mid_block': True,
            'reroute_request_timeout': 10.0,
        }]
    )

    # 10. RViz2 (optional)
    rviz_node = Node(
        package='rviz2',
        executable='rviz2',
        name='rviz2',
        output='screen',
        arguments=['-d', os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            'config', 'nav2_default.rviz'
        )],
        condition=IfCondition(use_rviz),
    )

    return LaunchDescription([
        # Arguments
        map_arg,
        params_arg,
        fms_server_arg,
        cart_id_arg,
        robot_ns_arg,
        use_rviz_arg,
        autostart_arg,

        # Nodes
        odom_to_tf_node,
        map_server_node,
        amcl_node,
        controller_node,
        planner_node,
        behavior_node,
        bt_navigator_node,
        velocity_smoother_node,
        lifecycle_manager_node,
        fms_bridge_node,
        rviz_node,
    ])
