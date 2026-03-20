pub mod graph;
pub mod reservation;
pub mod dwell;
mod time_astar;

pub use graph::WaypointGraph;
pub use reservation::{ReservationTable, TimedNode};
pub use time_astar::PlanResult;

/// 경로 계획 결과 (외부 전달용)
#[derive(Debug, Clone)]
pub struct PlannedRoute {
    /// 경유 노드 좌표 + 도착 시각: (x, y, timestep)
    pub waypoints: Vec<(f64, f64, u32)>,
    /// 총 소요 시간 (초)
    pub total_cost: u32,
}

/// 경로 계획: start 좌표 → goal 좌표
/// 그래프에서 nearest node를 찾아 A* 수행, 성공 시 예약까지 등록
pub fn plan_route(
    graph: &WaypointGraph,
    table: &mut ReservationTable,
    cart_id: i32,
    start: (f64, f64),
    goal: (f64, f64),
    t_start: u32,
) -> Option<PlannedRoute> {
    let start_node = graph.nearest_node(start.0, start.1);
    let goal_node = graph.nearest_node(goal.0, goal.1);

    let result = time_astar::search(graph, table, start_node, goal_node, t_start)?;

    // 예약 등록
    table.reserve(cart_id, &result.path);

    // 좌표로 변환
    let waypoints = result
        .path
        .iter()
        .map(|&(node_id, t)| {
            let n = &graph.nodes[node_id];
            (n.x, n.y, t)
        })
        .collect();

    Some(PlannedRoute {
        waypoints,
        total_cost: result.total_cost,
    })
}

/// 체류 예약: 특정 노드를 dwell_sec 동안 점유 등록
/// 피킹/드롭오프 등 정지 시간을 예약 테이블에 반영
/// 반환: 체류 종료 타임스텝 (= t_arrive + dwell_sec)
pub fn reserve_dwell(
    graph: &WaypointGraph,
    table: &mut ReservationTable,
    cart_id: i32,
    pos: (f64, f64),
    t_arrive: u32,
    dwell_sec: u32,
) -> u32 {
    let node = graph.nearest_node(pos.0, pos.1);
    let dwell_entries: Vec<TimedNode> = (t_arrive..t_arrive + dwell_sec)
        .map(|t| (node, t))
        .collect();
    table.reserve(cart_id, &dwell_entries);
    t_arrive + dwell_sec
}

/// 재계획: 기존 예약 해제 후 새 경로 탐색
pub fn replan(
    graph: &WaypointGraph,
    table: &mut ReservationTable,
    cart_id: i32,
    current_pos: (f64, f64),
    goal: (f64, f64),
    t_now: u32,
) -> Option<PlannedRoute> {
    // 기존 예약 해제
    table.release(cart_id);
    // 새 경로 계획
    plan_route(graph, table, cart_id, current_pos, goal, t_now)
}
