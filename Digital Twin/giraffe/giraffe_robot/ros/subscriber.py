import math

from rclpy.node import Node
from rclpy.time import Time
from tf2_ros import Buffer, TransformListener

from giraffe_robot.state import RobotState


class OdomSubscriber:
    """map → base_link TF를 조회하여 RobotState 위치를 맵 프레임 절대 좌표로 갱신한다.

    기존: /odom 토픽 구독 → 로봇 스폰 지점 기준 상대 좌표 (0,0 시작)
    변경: map → base_link TF lookup → SLAM 맵 기준 절대 좌표

    AMCL이 map→odom 변환을 제공하므로, map→base_link 조회 시
    odom→base_link (Unity 발행) + map→odom (AMCL 발행) 합산된 절대 좌표를 얻는다.
    """

    def __init__(self, node: Node, state: RobotState):
        self._state = state
        self._logger = node.get_logger()
        self._tf_available = False

        self._tf_buffer = Buffer()
        self._tf_listener = TransformListener(self._tf_buffer, node)

        ns = node.get_namespace().strip('/')
        self._map_frame = 'map'
        self._base_frame = f'{ns}/base_link' if ns else 'base_link'

        # 10Hz TF lookup (FMS 보고 주기 10Hz와 일치)
        node.create_timer(0.1, self._lookup_pose)
        self._logger.info(f'[OdomSub] TF lookup 시작: {self._map_frame} → {self._base_frame}')

    def _lookup_pose(self):
        try:
            t = self._tf_buffer.lookup_transform(
                self._map_frame, self._base_frame, Time())

            self._state.x = t.transform.translation.x
            self._state.y = t.transform.translation.y

            # quaternion → yaw
            q = t.transform.rotation
            siny_cosp = 2.0 * (q.w * q.z + q.x * q.y)
            cosy_cosp = 1.0 - 2.0 * (q.y * q.y + q.z * q.z)
            self._state.yaw = math.atan2(siny_cosp, cosy_cosp)

            if not self._tf_available:
                self._tf_available = True
                self._logger.info(
                    f'[OdomSub] TF 수신 시작 — '
                    f'위치: ({self._state.x:.2f}, {self._state.y:.2f})')

        except Exception:
            if self._tf_available:
                self._tf_available = False
                self._logger.warn('[OdomSub] TF 수신 중단 — map→base_link 조회 실패')
