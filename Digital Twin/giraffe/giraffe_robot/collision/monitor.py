"""
Edge-Based Collision Monitor
=============================
중앙 집중형 충돌 감시 노드.  ros_graph.json 의 Edge(구간) 기반으로
로봇 간 충돌을 감지하고, speed_override / speed_scale 토픽을 발행하여
감속·정지·재개를 지시한다.

실행:
    python3 -m giraffe_robot.collision.monitor \
        --ros-args -p robot_count:=20 \
                   -p graph_path:=/path/to/ros_graph.json
"""

import json
import math
import time as _time

import rclpy
from rclpy.node import Node
from nav_msgs.msg import Odometry
from std_msgs.msg import String, Float32

# ---------------------------------------------------------------------------
# 상수
# ---------------------------------------------------------------------------
CHECK_HZ = 5               # 충돌 체크 주기 (Hz)
OFF_GRAPH_THRESHOLD = 2.0   # Edge에서 이 이상 떨어지면 off-graph (m)
CONVERGE_PROGRESS = 0.7     # 공유 Waypoint 접근 판정 기준
SAFE_DISTANCE = 3.5         # 같은 Edge 위 이 거리 이내면 정지 (m)
WARN_DISTANCE = 6.0         # 같은 Edge 위 이 거리 이내면 감속 (m)
HEADON_IDLE_SEC = 5.0       # 마주보기 정지 후 IDLE 전환 시간 (s)
DEADLOCK_WARN_SEC = 15.0    # 교착 경고 시간 (s)
DEADLOCK_RELEASE_SEC = 30.0 # 교착 해제 시간 (s)
SLOW_FACTOR = 0.3           # 감속 시 속도 비율


# ---------------------------------------------------------------------------
# 그래프 로더
# ---------------------------------------------------------------------------
class WarehouseGraph:
    """ros_graph.json 을 파싱하여 인접 리스트 + 좌표를 관리."""

    def __init__(self, path: str):
        with open(path, 'r') as f:
            data = json.load(f)

        self.nodes: list[dict] = data['nodes']          # [{id, x, y, type}, ...]
        self.coords: list[tuple[float, float]] = [
            (n['x'], n['y']) for n in self.nodes
        ]
        self.n_nodes = len(self.nodes)

        # 인접 리스트 (양방향)
        self.adj: list[list[int]] = [[] for _ in range(self.n_nodes)]
        for e in data['edges']:
            a, b = e['from'], e['to']
            self.adj[a].append(b)
            self.adj[b].append(a)

    def nearest_node(self, x: float, y: float) -> int:
        """(x, y)에서 가장 가까운 노드 인덱스 반환."""
        best_id = 0
        best_d2 = float('inf')
        for i, (nx, ny) in enumerate(self.coords):
            d2 = (x - nx) ** 2 + (y - ny) ** 2
            if d2 < best_d2:
                best_d2 = d2
                best_id = i
        return best_id


# ---------------------------------------------------------------------------
# Edge 매핑 유틸
# ---------------------------------------------------------------------------
def _project_onto_segment(px, py, ax, ay, bx, by):
    """점 (px,py)를 선분 (ax,ay)-(bx,by)에 투영.
    Returns (perp_dist, progress) where progress ∈ [0, 1]."""
    dx, dy = bx - ax, by - ay
    len2 = dx * dx + dy * dy
    if len2 < 1e-12:
        return math.hypot(px - ax, py - ay), 0.0
    t = ((px - ax) * dx + (py - ay) * dy) / len2
    t = max(0.0, min(1.0, t))
    proj_x = ax + t * dx
    proj_y = ay + t * dy
    dist = math.hypot(px - proj_x, py - proj_y)
    return dist, t


def map_to_edge(graph: WarehouseGraph, rx, ry, tx, ty):
    """로봇 위치 (rx,ry)를 그래프 Edge에 매핑.
    Returns (edge_tuple, progress, heading_toward_node) or None (off-graph)."""
    nearest = graph.nearest_node(rx, ry)
    best_edge = None
    best_dist = float('inf')
    best_progress = 0.0
    best_neighbor = -1

    nx, ny = graph.coords[nearest]
    for nb in graph.adj[nearest]:
        nbx, nby = graph.coords[nb]
        dist, progress = _project_onto_segment(rx, ry, nx, ny, nbx, nby)
        if dist < best_dist:
            best_dist = dist
            best_edge = (min(nearest, nb), max(nearest, nb))
            best_progress = progress
            best_neighbor = nb

    if best_edge is None or best_dist > OFF_GRAPH_THRESHOLD:
        return None

    # 이동 방향 판단: target에 더 가까운 endpoint 쪽으로 향하고 있음
    na, nb_id = best_edge
    da = (tx - graph.coords[na][0]) ** 2 + (ty - graph.coords[na][1]) ** 2
    db = (tx - graph.coords[nb_id][0]) ** 2 + (ty - graph.coords[nb_id][1]) ** 2
    heading_toward = na if da < db else nb_id

    # progress 방향 보정: edge = (min_id, max_id) 기준
    # nearest 가 na 이면 progress 그대로, 아니면 1-progress
    if nearest != na:
        best_progress = 1.0 - best_progress

    return best_edge, best_progress, heading_toward


# ---------------------------------------------------------------------------
# 로봇 상태 (모니터 내부)
# ---------------------------------------------------------------------------
class RobotSlot:
    __slots__ = (
        'ns', 'x', 'y', 'cart_state', 'target_x', 'target_y',
        'edge', 'progress', 'heading_toward',
        'last_override', 'stop_since',
    )

    def __init__(self, ns: str):
        self.ns = ns
        self.x = 0.0
        self.y = 0.0
        self.cart_state = 1  # IDLE
        self.target_x = 0.0
        self.target_y = 0.0
        self.edge = None          # (a, b) or None
        self.progress = 0.0
        self.heading_toward = -1
        self.last_override = 1.0  # 마지막으로 발행한 speed_factor
        self.stop_since = None    # 정지 시작 시각 (float, epoch)


# ---------------------------------------------------------------------------
# 충돌 감시 노드
# ---------------------------------------------------------------------------
CART_STATE_MOVING = 2
CART_STATE_AVOIDING = 3


class CollisionMonitor(Node):

    def __init__(self):
        super().__init__('collision_monitor')

        # 파라미터
        self.declare_parameter('robot_count', 3)
        self.declare_parameter('graph_path', '')

        n_robots = self.get_parameter('robot_count').value
        graph_path = self.get_parameter('graph_path').value

        # 그래프 로드
        self._graph = WarehouseGraph(graph_path)
        self.get_logger().info(
            f'[CollisionMonitor] 그래프 로드 완료: '
            f'nodes={self._graph.n_nodes}, adj 합계='
            f'{sum(len(a) for a in self._graph.adj)}'
        )

        # 로봇 슬롯 초기화 + 토픽 구독/발행
        self._robots: dict[str, RobotSlot] = {}
        self._override_pubs: dict[str, object] = {}
        self._scale_pubs: dict[str, object] = {}

        for i in range(1, n_robots + 1):
            ns = f'robot_{i:02d}'
            slot = RobotSlot(ns)
            self._robots[ns] = slot

            # 구독: odom
            self.create_subscription(
                Odometry, f'/{ns}/odom',
                lambda msg, _ns=ns: self._on_odom(msg, _ns), 10)

            # 구독: robot_nav_state (JSON)
            self.create_subscription(
                String, f'/{ns}/robot_nav_state',
                lambda msg, _ns=ns: self._on_nav_state(msg, _ns), 10)

            # 발행: speed_override (JSON → navigator.py)
            self._override_pubs[ns] = self.create_publisher(
                String, f'/{ns}/speed_override', 10)

            # 발행: speed_scale (Float32 → Unity WaypointNavigator)
            self._scale_pubs[ns] = self.create_publisher(
                Float32, f'/{ns}/speed_scale', 10)

        # 준비 완료 체크
        self._n_robots = n_robots
        self._odom_ready: set[str] = set()
        self._all_ready = False
        self.create_timer(1.0, self._check_readiness)

        # 충돌 체크 타이머
        self.create_timer(1.0 / CHECK_HZ, self._check_conflicts)

        self.get_logger().info(
            f'[CollisionMonitor] 시작 — {n_robots}대 감시, {CHECK_HZ}Hz')

    # ------------------------------------------------------------------
    # 콜백: odom
    # ------------------------------------------------------------------
    def _on_odom(self, msg: Odometry, ns: str):
        slot = self._robots[ns]
        slot.x = msg.pose.pose.position.x
        slot.y = msg.pose.pose.position.y

        # 좌표가 (0,0)이 아니면 odom 수신 완료로 간주
        if not self._all_ready and ns not in self._odom_ready:
            if abs(slot.x) > 0.1 or abs(slot.y) > 0.1:
                self._odom_ready.add(ns)

    # ------------------------------------------------------------------
    # 준비 완료 체크 (1Hz)
    # ------------------------------------------------------------------
    def _check_readiness(self):
        if self._all_ready:
            return
        ready = len(self._odom_ready)
        total = self._n_robots
        pending = sorted(set(self._robots.keys()) - self._odom_ready)
        if ready < total:
            self.get_logger().warn(
                f'[CollisionMonitor] odom 수신 대기 중... '
                f'{ready}/{total} 준비 완료'
                + (f' (대기: {", ".join(pending[:5])}'
                   + ('...' if len(pending) > 5 else '') + ')'
                   if pending else ''))
        else:
            self._all_ready = True
            self.get_logger().warn(
                '============================================')
            self.get_logger().warn(
                f'  ✔ 전체 {total}대 로봇 odom 수신 완료 — 준비 OK')
            self.get_logger().warn(
                '============================================')

    # ------------------------------------------------------------------
    # 콜백: robot_nav_state
    # ------------------------------------------------------------------
    def _on_nav_state(self, msg: String, ns: str):
        slot = self._robots[ns]
        try:
            data = json.loads(msg.data)
            slot.cart_state = data.get('cart_state', 1)
            slot.target_x = data.get('target_x', 0.0)
            slot.target_y = data.get('target_y', 0.0)
        except json.JSONDecodeError:
            pass

    # ------------------------------------------------------------------
    # 충돌 체크 (CHECK_HZ 주기)
    # ------------------------------------------------------------------
    def _check_conflicts(self):
        graph = self._graph

        # 1) Edge 매핑 갱신 (MOVING / AVOIDING 로봇만)
        active: list[RobotSlot] = []
        for slot in self._robots.values():
            if slot.cart_state in (CART_STATE_MOVING, CART_STATE_AVOIDING):
                result = map_to_edge(
                    graph, slot.x, slot.y, slot.target_x, slot.target_y)
                if result is not None:
                    slot.edge, slot.progress, slot.heading_toward = result
                    active.append(slot)
                else:
                    slot.edge = None
            else:
                slot.edge = None

        # 2) 충돌 감지
        conflicts: dict[str, float] = {}  # ns → desired speed_factor

        n = len(active)
        for i in range(n):
            for j in range(i + 1, n):
                a, b = active[i], active[j]
                if a.edge is None or b.edge is None:
                    continue

                factor = self._evaluate_pair(a, b)
                if factor is not None:
                    if factor == self.HEADON:
                        # 마주보기 → 둘 다 정지
                        conflicts[a.ns] = min(conflicts.get(a.ns, 1.0), 0.0)
                        conflicts[b.ns] = min(conflicts.get(b.ns, 1.0), 0.0)
                    else:
                        loser = self._pick_loser(a, b)
                        cur = conflicts.get(loser.ns, 1.0)
                        conflicts[loser.ns] = min(cur, factor)

        # 3) override 발행 (상태 변화 시에만)
        now = _time.time()
        for ns, slot in self._robots.items():
            desired = conflicts.get(ns, 1.0)

            # 정지 타임아웃 체크
            if desired == 0.0:
                if slot.stop_since is None:
                    slot.stop_since = now
                elif now - slot.stop_since > HEADON_IDLE_SEC:
                    # 마주보기 등으로 10초 이상 정지 → IDLE 전환 요청
                    self.get_logger().warn(
                        f'[CollisionMonitor] {ns} → IDLE 전환 요청 '
                        f'({HEADON_IDLE_SEC}s 정지 초과, FMS 경로 재할당 대기)')
                    self._publish_override(ns, 0.0, abort=True)
                    slot.last_override = 0.0
                    slot.stop_since = None
                    continue
            else:
                slot.stop_since = None

            # 상태 변화 시에만 발행
            if abs(desired - slot.last_override) > 0.01:
                self._publish_override(ns, desired)
                slot.last_override = desired

    # ------------------------------------------------------------------
    # 쌍 평가: 충돌 유형 판별 → 감속 factor 반환 (None = 충돌 아님)
    # ------------------------------------------------------------------
    # 마주보기 여부 반환용 상수
    HEADON = -1.0

    def _evaluate_pair(self, a: RobotSlot, b: RobotSlot):
        # Case 1: Same-Edge 충돌
        if a.edge == b.edge:
            if a.heading_toward != b.heading_toward:
                # 마주보기 → 둘 다 정지 (특수값 반환)
                return self.HEADON
            else:
                # 같은 방향 → 실제 거리 기반 판정
                dist = math.hypot(a.x - b.x, a.y - b.y)
                if dist < SAFE_DISTANCE:
                    return 0.0          # 정지
                elif dist < WARN_DISTANCE:
                    return SLOW_FACTOR  # 감속
                return None

        # Case 2: Converging-Node 충돌
        shared = self._shared_endpoint(a.edge, b.edge)
        if shared is not None:
            a_toward_shared = (a.heading_toward == shared)
            b_toward_shared = (b.heading_toward == shared)

            if a_toward_shared and b_toward_shared:
                # 둘 다 공유 노드로 접근 중
                a_prog = self._progress_toward(a, shared)
                b_prog = self._progress_toward(b, shared)
                if a_prog > CONVERGE_PROGRESS and b_prog > CONVERGE_PROGRESS:
                    dist = math.hypot(a.x - b.x, a.y - b.y)
                    if dist < SAFE_DISTANCE:
                        return 0.0          # 정지
                    elif dist < WARN_DISTANCE:
                        return SLOW_FACTOR  # 감속

        return None

    # ------------------------------------------------------------------
    # 유틸: 두 Edge의 공유 endpoint
    # ------------------------------------------------------------------
    @staticmethod
    def _shared_endpoint(edge_a, edge_b):
        """두 Edge가 공유하는 노드를 반환. 없으면 None."""
        sa = set(edge_a)
        sb = set(edge_b)
        common = sa & sb
        return common.pop() if common else None

    # ------------------------------------------------------------------
    # 유틸: 특정 노드 방향 진행률
    # ------------------------------------------------------------------
    @staticmethod
    def _progress_toward(slot: RobotSlot, node_id: int):
        """slot이 node_id 방향으로 얼마나 진행했는지 (0~1)."""
        if slot.edge is None:
            return 0.0
        na, nb = slot.edge
        if node_id == nb:
            return slot.progress      # progress=1.0이면 nb에 도착
        elif node_id == na:
            return 1.0 - slot.progress  # progress=0.0이면 na에 도착
        return 0.0

    # ------------------------------------------------------------------
    # 우선순위: 누가 양보하는가 (loser 반환)
    # ------------------------------------------------------------------
    @staticmethod
    def _pick_loser(a: RobotSlot, b: RobotSlot) -> RobotSlot:
        """남은 거리가 긴 로봇이 양보. 동점이면 높은 ID가 양보."""
        dist_a = math.hypot(a.x - a.target_x, a.y - a.target_y)
        dist_b = math.hypot(b.x - b.target_x, b.y - b.target_y)
        if abs(dist_a - dist_b) > 0.5:
            return a if dist_a > dist_b else b
        # 동점 → ns 비교 (높은 번호가 양보)
        return a if a.ns > b.ns else b

    # ------------------------------------------------------------------
    # speed_override + speed_scale 발행
    # ------------------------------------------------------------------
    def _publish_override(self, ns: str, factor: float, abort: bool = False):
        # Python navigator용 (speed_override)
        override_msg = String()
        override_msg.data = json.dumps({'speed_factor': factor, 'abort': abort})
        self._override_pubs[ns].publish(override_msg)

        # Unity WaypointNavigator용 (speed_scale)
        scale_msg = Float32()
        scale_msg.data = float(factor)
        self._scale_pubs[ns].publish(scale_msg)

        if factor == 0.0:
            self.get_logger().warn(
                f'[CollisionMonitor] {ns} → STOP (factor=0.0)')
        elif factor < 1.0:
            self.get_logger().warn(
                f'[CollisionMonitor] {ns} → 감속 (factor={factor:.1f})')
        else:
            self.get_logger().warn(
                f'[CollisionMonitor] {ns} → 정상 복귀 (factor=1.0)')


# ---------------------------------------------------------------------------
# 엔트리포인트
# ---------------------------------------------------------------------------
def main():
    import sys
    rclpy.init(args=sys.argv)
    node = CollisionMonitor()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
