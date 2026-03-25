use std::collections::{BinaryHeap, HashMap};

use super::graph::WaypointGraph;
use super::reservation::{ReservationTable, TimedNode};

/// 대기 1회당 비용 (초)
const WAIT_COST: u32 = 1;

/// 탐색 최대 타임스텝 제한 (무한 루프 방지)
/// 3000 → 10000: DROPOFF 등 병목 구역에서 다수 카트 예약이 몰릴 때
/// 3000초 내 빈 슬롯을 못 찾아 경로 탐색 실패하는 문제 완화
const MAX_TIMESTEP: u32 = 10000;

/// A* 탐색 결과
#[derive(Debug)]
pub struct PlanResult {
    /// 경로: [(node_id, timestep), ...]  시작→도착 순서
    pub path: Vec<TimedNode>,
    /// 총 비용 (초)
    pub total_cost: u32,
}

/// 우선순위 큐 항목
#[derive(Debug, Clone, Eq, PartialEq)]
struct State {
    f: u32,        // g + h
    g: u32,        // 현재까지 비용
    node: usize,
    time: u32,
}

impl Ord for State {
    fn cmp(&self, other: &Self) -> std::cmp::Ordering {
        // f가 같으면 g가 큰 쪽(목표에 가까운 쪽) 우선
        other.f.cmp(&self.f).then_with(|| self.g.cmp(&other.g))
    }
}

impl PartialOrd for State {
    fn partial_cmp(&self, other: &Self) -> Option<std::cmp::Ordering> {
        Some(self.cmp(other))
    }
}

/// Time-Space A* 경로 탐색
///
/// - `graph`: 웨이포인트 그래프
/// - `table`: 예약 테이블 (다른 카트의 점유 정보)
/// - `start`: 출발 노드 ID
/// - `goal`: 도착 노드 ID
/// - `t_start`: 출발 타임스텝
///
/// 반환: 경로를 찾으면 `Some(PlanResult)`, 못 찾으면 `None`
pub fn search(
    graph: &WaypointGraph,
    table: &ReservationTable,
    start: usize,
    goal: usize,
    t_start: u32,
) -> Option<PlanResult> {
    if start == goal {
        return Some(PlanResult {
            path: vec![(start, t_start)],
            total_cost: 0,
        });
    }

    let h0 = graph.heuristic(start, goal);

    let mut open = BinaryHeap::new();
    // (node, time) → 최소 g값
    let mut best_g: HashMap<(usize, u32), u32> = HashMap::new();
    // (node, time) → 이전 (node, time) — 경로 역추적용
    let mut came_from: HashMap<(usize, u32), (usize, u32)> = HashMap::new();

    open.push(State {
        f: h0,
        g: 0,
        node: start,
        time: t_start,
    });
    best_g.insert((start, t_start), 0);

    while let Some(current) = open.pop() {
        let (cn, ct) = (current.node, current.time);

        // 도착
        if cn == goal {
            let path = reconstruct(&came_from, start, t_start, goal, ct);
            return Some(PlanResult {
                path,
                total_cost: current.g,
            });
        }

        // 이미 더 좋은 경로로 방문한 상태면 스킵
        if let Some(&bg) = best_g.get(&(cn, ct)) {
            if current.g > bg {
                continue;
            }
        }

        // 타임스텝 제한
        if ct >= t_start + MAX_TIMESTEP {
            continue;
        }

        // ── 이웃 확장 ──

        // 1) 이동: 인접 노드로 이동
        for edge in &graph.adjacency[cn] {
            let next_time = ct + edge.cost;
            let next_node = edge.to;

            // 도착 시점에 예약 충돌 확인
            if !table.is_available(next_node, next_time) {
                continue;
            }

            // 이동 경로 중간 타임스텝 충돌도 확인 (cost > 1인 경우)
            let mut blocked = false;
            for t in (ct + 1)..next_time {
                // 중간 시간에는 출발 노드에서 이동 중이므로
                // 출발 노드도 점유하지 않도록 체크
                if !table.is_available(cn, t) {
                    blocked = true;
                    break;
                }
            }
            if blocked {
                continue;
            }

            let new_g = current.g + edge.cost;
            let key = (next_node, next_time);

            if new_g < *best_g.get(&key).unwrap_or(&u32::MAX) {
                best_g.insert(key, new_g);
                came_from.insert(key, (cn, ct));
                let h = graph.heuristic(next_node, goal);
                open.push(State {
                    f: new_g + h,
                    g: new_g,
                    node: next_node,
                    time: next_time,
                });
            }
        }

        // 2) 대기: 같은 노드에서 1초 대기
        let wait_time = ct + WAIT_COST;
        if table.is_available(cn, wait_time) {
            let new_g = current.g + WAIT_COST;
            let key = (cn, wait_time);

            if new_g < *best_g.get(&key).unwrap_or(&u32::MAX) {
                best_g.insert(key, new_g);
                came_from.insert(key, (cn, ct));
                let h = graph.heuristic(cn, goal);
                open.push(State {
                    f: new_g + h,
                    g: new_g,
                    node: cn,
                    time: wait_time,
                });
            }
        }
    }

    // 경로 없음
    None
}

/// came_from 맵에서 경로 역추적
fn reconstruct(
    came_from: &HashMap<(usize, u32), (usize, u32)>,
    start: usize,
    t_start: u32,
    goal: usize,
    t_goal: u32,
) -> Vec<TimedNode> {
    let mut path = vec![(goal, t_goal)];
    let mut current = (goal, t_goal);

    while current != (start, t_start) {
        let prev = came_from[&current];
        path.push(prev);
        current = prev;
    }

    path.reverse();
    path
}
