"""
GiraffeBot Nav2 Launch File — Multi-Robot Support
==================================================
robot_namespace 인자로 로봇별 Nav2 스택을 독립 실행.
params 내 'robot_01' 문자열을 실제 네임스페이스로 단순 치환.

사용법:
  # 단일 로봇 (기본)
  ros2 launch giraffe_nav2 giraffe_nav2.launch.py

  # 특정 로봇
  ros2 launch giraffe_nav2 giraffe_nav2.launch.py robot_namespace:=robot_02

  # RViz 포함
  ros2 launch giraffe_nav2 giraffe_nav2.launch.py use_rviz:=true
"""

import os
import tempfile
from launch import LaunchDescription
from launch.actions import (
    DeclareLaunchArgument,
    GroupAction,
)
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration
from launch.substitution import Substitution
from launch.launch_context import LaunchContext
from launch_ros.actions import Node, PushRosNamespace


class TextReplacedYaml(Substitution):
    """YAML 파일을 파싱하지 않고 단순 텍스트 치환만 수행.

    RewrittenYaml은 YAML을 파싱→재직렬화하면서 critics 등
    중첩 구조를 망가뜨리므로, 단순 str.replace로 대체한다.
    root_key가 지정되면 전체 내용을 해당 키 아래로 들여쓰기하여
    네임스페이스 노드가 파라미터를 올바르게 로드하도록 한다.
    """

    def __init__(self, source_file, replacements, root_key=None):
        super().__init__()
        self._source_file = source_file
        self._replacements = replacements  # {old_str: LaunchConfiguration}
        self._root_key = root_key          # Substitution or None

    def describe(self):
        return 'TextReplacedYaml({})'.format(self._source_file.describe())

    def perform(self, context: LaunchContext):
        source_path = self._source_file.perform(context)
        with open(source_path, 'r') as f:
            content = f.read()

        for old_str, new_sub in self._replacements.items():
            new_str = new_sub.perform(context)
            content = content.replace(old_str, new_str)

        # root_key가 있으면 전체 YAML을 해당 키 아래로 래핑
        # 네임스페이스 노드가 params를 찾으려면 YAML에 네임스페이스 키가 필요
        if self._root_key is not None:
            key = self._root_key.perform(context)
            if key:
                indented = '\n'.join(
                    '  ' + line if line.strip() else line
                    for line in content.splitlines()
                )
                content = key + ':\n' + indented + '\n'

        tmp = tempfile.NamedTemporaryFile(
            mode='w', suffix='.yaml', prefix='nav2_params_', delete=False)
        tmp.write(content)
        tmp.close()
        return tmp.name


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

    # === TextReplacedYaml: robot_01 → 실제 네임스페이스로 단순 텍스트 치환 ===
    # RewrittenYaml은 YAML 파싱→재직렬화 시 critics 리스트 등을 망가뜨림
    # root_key로 네임스페이스를 YAML 최상위에 래핑 (네임스페이스 노드 파라미터 로딩에 필수)
    rewritten_params = TextReplacedYaml(
        source_file=params_file,
        replacements={'robot_01': robot_ns},
        root_key=robot_ns,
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
