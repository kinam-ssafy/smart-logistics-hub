"""
전방 충돌 회피 노드
- 모든 로봇의 odom을 구독하여 위치 추적
- 각 로봇의 cmd_vel을 구독하여 이동 방향 파악
- 이동 방향 전방 직사각형 영역에 다른 로봇이 있으면 /{ns}/front_blocked (Bool) 발행
- ID 우선순위: 번호 낮은 로봇이 우선 통과
"""

import math
import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy
from nav_msgs.msg import Odometry
from geometry_msgs.msg import Twist
from std_msgs.msg import Bool


class FrontAvoidanceNode(Node):
    def __init__(self):
        super().__init__('front_avoidance_node')

        # ── 파라미터 ──
        self.declare_parameter('robot_count', 20)
        self.declare_parameter('detect_distance', 1.0)
        self.declare_parameter('detect_half_width', 0.4)
        self.declare_parameter('robot_radius', 0.3)
        self.declare_parameter('check_hz', 10.0)
        self.declare_parameter('namespace_format', 'robot_{:02d}')

        self.robot_count = self.get_parameter('robot_count').value
        self.detect_distance = self.get_parameter('detect_distance').value
        self.detect_half_width = self.get_parameter('detect_half_width').value
        self.robot_radius = self.get_parameter('robot_radius').value
        check_hz = self.get_parameter('check_hz').value
        ns_fmt = self.get_parameter('namespace_format').value

        # 파라미터 변경 콜백
        self.add_on_set_parameters_callback(self._on_param_change)

        # ── 로봇별 상태 ──
        self.positions: dict[str, tuple[float, float]] = {}   # ns → (x, y)  ROS XY
        self.velocities: dict[str, tuple[float, float]] = {}  # ns → (vx, vy) ROS XY
        self.robot_ids: dict[str, int] = {}                   # ns → 숫자 ID
        self.blocked_pubs: dict[str, any] = {}

        qos = QoSProfile(depth=5, reliability=ReliabilityPolicy.BEST_EFFORT)

        for i in range(1, self.robot_count + 1):
            ns = ns_fmt.format(i)
            self.robot_ids[ns] = i
            self.positions[ns] = (0.0, 0.0)
            self.velocities[ns] = (0.0, 0.0)

            # odom 구독
            self.create_subscription(
                Odometry, f'/{ns}/odom',
                lambda msg, _ns=ns: self._on_odom(_ns, msg), qos)

            # cmd_vel 구독 (방향 파악용)
            self.create_subscription(
                Twist, f'/{ns}/cmd_vel',
                lambda msg, _ns=ns: self._on_cmd_vel(_ns, msg), qos)

            # blocked 발행
            self.blocked_pubs[ns] = self.create_publisher(
                Bool, f'/{ns}/front_blocked', 10)

        # ── 주기적 체크 타이머 ──
        self.create_timer(1.0 / check_hz, self._check_all)

        self.get_logger().info(
            f'FrontAvoidance: {self.robot_count}대 감시, '
            f'dist={self.detect_distance}m, width={self.detect_half_width * 2}m, '
            f'radius={self.robot_radius}m, {check_hz}Hz')

    # ── 파라미터 동적 변경 ──
    def _on_param_change(self, params):
        from rcl_interfaces.msg import SetParametersResult
        for p in params:
            if p.name == 'detect_distance':
                self.detect_distance = p.value
            elif p.name == 'detect_half_width':
                self.detect_half_width = p.value
            elif p.name == 'robot_radius':
                self.robot_radius = p.value
        self.get_logger().info(
            f'Params updated: dist={self.detect_distance}, '
            f'half_width={self.detect_half_width}, radius={self.robot_radius}')
        return SetParametersResult(successful=True)

    # ── 콜백 ──
    def _on_odom(self, ns: str, msg: Odometry):
        p = msg.pose.pose.position
        self.positions[ns] = (p.x, p.y)

    def _on_cmd_vel(self, ns: str, msg: Twist):
        self.velocities[ns] = (msg.linear.x, msg.linear.y)

    # ── 전방 체크 (전체 로봇) ──
    def _check_all(self):
        detect_dist = self.detect_distance
        half_width = self.detect_half_width
        radius = self.robot_radius
        max_range_sq = (radius + detect_dist) ** 2 + half_width ** 2

        namespaces = list(self.robot_ids.keys())

        for ns in namespaces:
            vx, vy = self.velocities[ns]
            speed = math.hypot(vx, vy)

            # 정지 상태면 blocked 아님
            if speed < 0.001:
                self._publish_blocked(ns, False)
                continue

            # 이동 방향 정규화
            fwd_x = vx / speed
            fwd_y = vy / speed
            # 직교 벡터 (오른쪽)
            right_x = -fwd_y
            right_y = fwd_x

            my_x, my_y = self.positions[ns]
            my_id = self.robot_ids[ns]
            blocked = False

            for other_ns in namespaces:
                if other_ns == ns:
                    continue

                # ID 우선순위: 내 번호가 낮으면 상대 무시
                if my_id < self.robot_ids[other_ns]:
                    continue

                ox, oy = self.positions[other_ns]
                dx = ox - my_x
                dy = oy - my_y

                dist_sq = dx * dx + dy * dy
                if dist_sq > max_range_sq or dist_sq < 0.001:
                    continue

                # 전방 투영
                fwd_proj = dx * fwd_x + dy * fwd_y
                if fwd_proj < radius or fwd_proj > radius + detect_dist:
                    continue

                # 측면 투영
                lat_proj = abs(dx * right_x + dy * right_y)
                if lat_proj > half_width:
                    continue

                blocked = True
                break

            self._publish_blocked(ns, blocked)

    def _publish_blocked(self, ns: str, blocked: bool):
        msg = Bool()
        msg.data = blocked
        self.blocked_pubs[ns].publish(msg)


def main(args=None):
    rclpy.init(args=args)
    node = FrontAvoidanceNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
