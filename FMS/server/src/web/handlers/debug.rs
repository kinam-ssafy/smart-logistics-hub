use axum::extract::State;
use axum::Json;
use serde::{Deserialize, Serialize};

use crate::planner::{self, dwell};
use crate::planner::dwell::{DROPOFF_DWELL, CHARGE_DOCK_DWELL};
use crate::web::state::AppState;

/// 요청: 피킹 대상 목록 + 출발 좌표 + 충전 구역 좌표
#[derive(Deserialize)]
pub struct DebugPlanRequest {
    /// 카트 출발 좌표 (ROS2)
    pub start_x: f64,
    pub start_y: f64,
    /// 피킹 대상 목록
    pub picks: Vec<PickInfo>,
    /// 반출 구역 좌표 (생략 시 Export_Zone_Way 첫 번째 사용)
    pub dropoff_x: Option<f64>,
    pub dropoff_y: Option<f64>,
    /// 충전 구역 좌표 (생략 시 charging_zones 첫 번째 사용)
    pub charge_x: Option<f64>,
    pub charge_y: Option<f64>,
}

#[derive(Deserialize)]
pub struct PickInfo {
    pub x: f64,
    pub y: f64,
    pub floor: u32,
    pub count: Option<u32>, // 기본 1
}

/// 응답: 전체 경로 + 구간별 상세
#[derive(Serialize)]
pub struct DebugPlanResponse {
    pub success: bool,
    pub total_time_sec: u32,
    pub total_nodes: usize,
    pub segments: Vec<Segment>,
    pub full_path: Vec<PathPoint>,
}

#[derive(Serialize)]
pub struct Segment {
    pub label: String,
    pub from: (f64, f64),
    pub to: (f64, f64),
    pub travel_sec: u32,
    pub dwell_sec: u32,
    pub waypoint_count: usize,
}

#[derive(Serialize)]
pub struct PathPoint {
    pub x: f64,
    pub y: f64,
    pub t: u32,
    pub action: String,
}

pub async fn debug_plan(
    State(state): State<AppState>,
    Json(req): Json<DebugPlanRequest>,
) -> Json<serde_json::Value> {
    let graph = &state.fms.graph;
    let map = &state.fms.map;

    // 디버그용 임시 예약 테이블 (실제 테이블에 영향 없음)
    let mut table = crate::planner::ReservationTable::new();
    let cart_id = -1; // 디버그용 가짜 ID

    let mut segments: Vec<Segment> = Vec::new();
    let mut full_path: Vec<PathPoint> = Vec::new();
    let mut t: u32 = state.fms.now_t();
    let t_start = t;
    let mut current_pos = (req.start_x, req.start_y);

    // ── PICKUP × N ──
    for (i, pick) in req.picks.iter().enumerate() {
        let goal = (pick.x, pick.y);
        let route = match planner::plan_route(graph, &mut table, cart_id, current_pos, goal, t) {
            Some(r) => r,
            None => {
                return Json(serde_json::json!({
                    "success": false,
                    "error": format!("pick_{} 경로 탐색 실패: ({}, {}) → ({}, {})", i, current_pos.0, current_pos.1, goal.0, goal.1)
                }));
            }
        };

        let travel = route.total_cost;
        t = route.waypoints.last().map(|&(_, _, t)| t).unwrap_or(t);

        // 이동 웨이포인트 추가
        for &(x, y, pt) in route.waypoints.iter().skip(1) {
            full_path.push(PathPoint { x, y, t: pt, action: "MOVE".into() });
        }

        let count = pick.count.unwrap_or(1);
        let dwell_sec = dwell::pickup_dwell(pick.floor, count);
        t = planner::reserve_dwell(graph, &mut table, cart_id, goal, t, dwell_sec);

        full_path.push(PathPoint {
            x: goal.0, y: goal.1, t,
            action: format!("PICKUP({}층×{}개, {}초)", pick.floor, count, dwell_sec),
        });

        segments.push(Segment {
            label: format!("pick_{}", i),
            from: current_pos,
            to: goal,
            travel_sec: travel,
            dwell_sec,
            waypoint_count: route.waypoints.len(),
        });

        current_pos = goal;
    }

    // ── DROPOFF ──
    let dropoff_pos = match (req.dropoff_x, req.dropoff_y) {
        (Some(x), Some(y)) => (x, y),
        _ => {
            // Export_Zone_Way 첫 번째
            match map.zone_waypoints.get("Export_Zone_Way").and_then(|pts| pts.first()) {
                Some(wp) => (wp.x, wp.y),
                None => {
                    return Json(serde_json::json!({
                        "success": false,
                        "error": "Export_Zone_Way 좌표 없음"
                    }));
                }
            }
        }
    };

    {
        let goal = dropoff_pos;
        let route = match planner::plan_route(graph, &mut table, cart_id, current_pos, goal, t) {
            Some(r) => r,
            None => {
                return Json(serde_json::json!({
                    "success": false,
                    "error": format!("dropoff 경로 탐색 실패")
                }));
            }
        };

        let travel = route.total_cost;
        t = route.waypoints.last().map(|&(_, _, t)| t).unwrap_or(t);

        for &(x, y, pt) in route.waypoints.iter().skip(1) {
            full_path.push(PathPoint { x, y, t: pt, action: "MOVE".into() });
        }

        t = planner::reserve_dwell(graph, &mut table, cart_id, goal, t, DROPOFF_DWELL);

        full_path.push(PathPoint {
            x: goal.0, y: goal.1, t,
            action: format!("DROPOFF({}초)", DROPOFF_DWELL),
        });

        segments.push(Segment {
            label: "dropoff".into(),
            from: current_pos,
            to: goal,
            travel_sec: travel,
            dwell_sec: DROPOFF_DWELL,
            waypoint_count: route.waypoints.len(),
        });

        current_pos = goal;
    }

    // ── END_WAY_POINT ──
    if let Some(end_wp) = map.zone_waypoints.get("End_Way_Point").and_then(|pts| pts.first()) {
        let goal = (end_wp.x, end_wp.y);
        if let Some(route) = planner::plan_route(graph, &mut table, cart_id, current_pos, goal, t) {
            let travel = route.total_cost;
            t = route.waypoints.last().map(|&(_, _, t)| t).unwrap_or(t);

            for &(x, y, pt) in route.waypoints.iter().skip(1) {
                full_path.push(PathPoint { x, y, t: pt, action: "MOVE".into() });
            }

            full_path.push(PathPoint {
                x: goal.0, y: goal.1, t,
                action: "END_WAY_POINT".into(),
            });

            segments.push(Segment {
                label: "end_way_point".into(),
                from: current_pos,
                to: goal,
                travel_sec: travel,
                dwell_sec: 0,
                waypoint_count: route.waypoints.len(),
            });

            current_pos = goal;
        }
    }

    // ── CHARGE ──
    let charge_pos = match (req.charge_x, req.charge_y) {
        (Some(x), Some(y)) => (x, y),
        _ => {
            // charging_zones 첫 번째
            match map.charging_zones.first() {
                Some(cz) => (cz.x, cz.y),
                None => {
                    return Json(serde_json::json!({
                        "success": false,
                        "error": "충전 구역 좌표 없음"
                    }));
                }
            }
        }
    };

    {
        let goal = charge_pos;
        let route = match planner::plan_route(graph, &mut table, cart_id, current_pos, goal, t) {
            Some(r) => r,
            None => {
                return Json(serde_json::json!({
                    "success": false,
                    "error": format!("charge 경로 탐색 실패")
                }));
            }
        };

        let travel = route.total_cost;
        t = route.waypoints.last().map(|&(_, _, t)| t).unwrap_or(t);

        for &(x, y, pt) in route.waypoints.iter().skip(1) {
            full_path.push(PathPoint { x, y, t: pt, action: "MOVE".into() });
        }

        full_path.push(PathPoint {
            x: goal.0, y: goal.1, t,
            action: format!("CHARGE(도킹 {}초)", CHARGE_DOCK_DWELL),
        });

        segments.push(Segment {
            label: "charge".into(),
            from: current_pos,
            to: goal,
            travel_sec: travel,
            dwell_sec: CHARGE_DOCK_DWELL,
            waypoint_count: route.waypoints.len(),
        });
    }

    let total_time = t - t_start;

    Json(serde_json::json!(DebugPlanResponse {
        success: true,
        total_time_sec: total_time,
        total_nodes: full_path.len(),
        segments,
        full_path,
    }))
}
