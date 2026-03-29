use sqlx::PgPool;
use crate::proto::fms_v1::{MissionCommand, MissionNode, CommandType, ActionType};
use crate::state::FmsState;
use crate::planner::{self, PlannedRoute};
use crate::planner::dwell::{self, DROPOFF_DWELL, CHARGE_DOCK_DWELL};
use super::{order_query, tote_query, zone_query, mission_query, node_builder};

fn generate_mission_id(order_id: i32) -> String {
    let ts = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .unwrap_or_default()
        .as_millis();
    format!("MSN_{}_{}", order_id, ts)
}

/// 직선 구간의 중간 웨이포인트 제거 — 방향 전환점만 유지
///
/// 세 점 A(last kept) → B(current) → C(next)의 외적(cross product z성분)이 0이면
/// B는 A→C 직선 위에 있으므로 제거한다.
/// ReservationTable은 원본 전체 경로를 사용하므로 충돌 회피 로직에는 영향 없음.
// fn compress_waypoints(pts: &[(f64, f64, u32)]) -> Vec<(f64, f64, u32)> {
//     if pts.len() <= 2 {
//         return pts.to_vec();
//     }
//     let mut out = vec![pts[0]];
//     for i in 1..pts.len() - 1 {
//         let (ax, ay, _) = *out.last().unwrap();
//         let (bx, by, _) = pts[i];
//         let (cx, cy, _) = pts[i + 1];
//         // AB × AC (z성분): 0이면 A·B·C 공선 → B 제거
//         let cross = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax);
//         if cross.abs() > 1e-6 {
//             out.push(pts[i]);
//         }
//     }
//     out.push(*pts.last().unwrap());
//     out
// }

/// 경로 계획 결과를 ACTION_NONE 이동 노드들로 변환
/// 시작점(=이전 노드 위치)은 제외, 중간~도착 웨이포인트만 포함
/// 직선 구간은 compress_waypoints로 압축 후 전달
fn route_to_move_nodes(route: &PlannedRoute, base_index: usize) -> Vec<MissionNode> {
    route.waypoints.iter().skip(1).enumerate().map(|(i, &(x, y, _t))| {
        MissionNode {
            node_id: format!("move_{}_{}", base_index, i),
            target_x: x as f32,
            target_y: y as f32,
            action: ActionType::ActionNone as i32,
            target_item: String::new(),
            target_quantity: 0,
            target_floor: 0,
        }
    }).collect()
}

pub async fn build_mission(
    pool: &PgPool,
    fms: &FmsState,
    cart_id: i32,
    order_id: i32,
) -> Option<MissionCommand> {
    let lines = order_query::fetch_order_lines(pool, order_id).await;
    if lines.is_empty() {
        eprintln!("[build_mission] 실패: order={order_id} 주문 라인 없음 (order_lines PENDING 없음)");
        return None;
    }

    let targets = tote_query::fetch_pick_targets(pool, &lines).await;
    if targets.is_empty() {
        eprintln!("[build_mission] 실패: order={order_id} 피킹 대상 tote 없음 (재고 소진 또는 item 매핑 오류)");
        return None;
    }

    let (dropoff, charge) = tokio::join!(
        zone_query::fetch_dropoff_zone(pool),
        zone_query::fetch_charge_zone(pool, cart_id),
    );
    let dropoff = match dropoff {
        Some(d) => d,
        None => { eprintln!("[build_mission] 실패: DROPOFF 구역 없음 (map_zones 확인)"); return None; }
    };
    let charge = match charge {
        Some(c) => c,
        None => { eprintln!("[build_mission] 실패: cart={cart_id} 충전 구역 없음 (home_zone_id 미설정)"); return None; }
    };

    // 카트 현재 위치 가져오기
    let (cart_x, cart_y) = {
        let carts = fms.carts.read().await;
        match carts.get(cart_id) {
            Some(cart) => (cart.x as f64, cart.y as f64),
            None => { eprintln!("[build_mission] 실패: cart={cart_id} 위치 정보 없음 (gRPC 연결 전?)"); return None; }
        }
    };

    let graph = &fms.graph;
    let mut table = fms.reservations.write().await;

    // 이전 빌드 시도에서 실패 후 남은 고아 예약 정리
    // (중간 실패 시 앞 구간 예약이 누수되는 문제 방지)
    table.release(cart_id);

    let mission_id = generate_mission_id(order_id);
    let mut nodes: Vec<MissionNode> = Vec::new();
    let mut t: u32 = fms.now_t(); // 서버 시작 기준 현재 시각
    let mut current_pos = (cart_x, cart_y);
    let mut segment_idx: usize = 0;

    // 경로 로그용
    let mut route_log: Vec<String> = Vec::new();
    route_log.push(format!("  출발: ({:.2}, {:.2})", cart_x, cart_y));

    // ── PICKUP × N ──
    for (i, target) in targets.iter().enumerate() {
        let goal = (target.ros_x, target.ros_y);

        let route = match planner::plan_route(graph, &mut table, cart_id, current_pos, goal, t) {
            Some(r) => r,
            None => { eprintln!("[build_mission] 실패: PICKUP[{i}] 경로 없음 ({:.2},{:.2}) → ({:.2},{:.2})", current_pos.0, current_pos.1, goal.0, goal.1); return None; }
        };
        let arrive_t = route.waypoints.last().map(|&(_, _, t)| t).unwrap_or(t);
        let travel = arrive_t - t;
        t = arrive_t;

        // 통로 접근 노드 위치 저장 (PICKUP 후 복귀 기준점)
        let approach_pos = route.waypoints.last()
            .map(|&(x, y, _)| (x, y))
            .unwrap_or(goal);

        nodes.extend(route_to_move_nodes(&route, segment_idx));
        segment_idx += 1;

        nodes.push(node_builder::build_pickup_node(target, i));

        let dwell_sec = dwell::pickup_dwell(target.floor_level as u32, 1);
        t = planner::reserve_dwell(graph, &mut table, cart_id, goal, t, dwell_sec);

        // PICKUP 완료 후 통로 노드로 복귀 — 다음 경로의 시작점을 그래프 노드에 맞춤
        nodes.push(MissionNode {
            node_id: format!("return_{}", i),
            target_x: approach_pos.0 as f32,
            target_y: approach_pos.1 as f32,
            action: ActionType::ActionNone as i32,
            target_item: String::new(),
            target_quantity: 0,
            target_floor: 0,
        });

        route_log.push(format!(
            "  → PICKUP[{}] {} (바코드:{}) 층={} ({:.2}, {:.2}) | 이동 {}초 + 피킹 {}초",
            i, target.item_name, target.barcode, target.floor_level, goal.0, goal.1, travel, dwell_sec
        ));

        current_pos = approach_pos;
    }

    // ── DROPOFF ──
    {
        let goal = (dropoff.ros_x, dropoff.ros_y);
        let route = match planner::plan_route(graph, &mut table, cart_id, current_pos, goal, t) {
            Some(r) => r,
            None => { eprintln!("[build_mission] 실패: DROPOFF 경로 없음 ({:.2},{:.2}) → ({:.2},{:.2})", current_pos.0, current_pos.1, goal.0, goal.1); return None; }
        };
        let arrive_t = route.waypoints.last().map(|&(_, _, t)| t).unwrap_or(t);
        let travel = arrive_t - t;
        t = arrive_t;

        nodes.extend(route_to_move_nodes(&route, segment_idx));
        segment_idx += 1;

        nodes.push(node_builder::build_dropoff_node(&dropoff));
        t = planner::reserve_dwell(graph, &mut table, cart_id, goal, t, DROPOFF_DWELL);

        route_log.push(format!(
            "  → DROPOFF ({:.2}, {:.2}) | 이동 {}초 + 반출 {}초",
            goal.0, goal.1, travel, DROPOFF_DWELL
        ));

        current_pos = goal;
    }

    // ── END_WAY_POINT ──
    {
        let end_wp = match fms.map.zone_waypoints.get("End_Way_Point").and_then(|pts| pts.first()) {
            Some(wp) => wp,
            None => { eprintln!("[build_mission] 실패: End_Way_Point 구역 없음 (ros_waypoints.json 확인)"); return None; }
        };
        let goal = (end_wp.x, end_wp.y);

        let route = match planner::plan_route(graph, &mut table, cart_id, current_pos, goal, t) {
            Some(r) => r,
            None => { eprintln!("[build_mission] 실패: END_WAY_POINT 경로 없음 ({:.2},{:.2}) → ({:.2},{:.2})", current_pos.0, current_pos.1, goal.0, goal.1); return None; }
        };
        let arrive_t = route.waypoints.last().map(|&(_, _, t)| t).unwrap_or(t);
        let travel = arrive_t - t;
        t = arrive_t;

        nodes.extend(route_to_move_nodes(&route, segment_idx));
        segment_idx += 1;

        nodes.push(MissionNode {
            node_id: "end_way".into(),
            target_x: end_wp.x as f32,
            target_y: end_wp.y as f32,
            action: ActionType::ActionNone as i32,
            target_item: String::new(),
            target_quantity: 0,
            target_floor: 0,
        });

        route_log.push(format!(
            "  → END_WAY_POINT ({:.2}, {:.2}) | 이동 {}초",
            goal.0, goal.1, travel
        ));

        current_pos = goal;
    }

    // ── CHARGE ──
    {
        let goal = (charge.ros_x, charge.ros_y);
        let route = match planner::plan_route(graph, &mut table, cart_id, current_pos, goal, t) {
            Some(r) => r,
            None => { eprintln!("[build_mission] 실패: CHARGE 경로 없음 ({:.2},{:.2}) → ({:.2},{:.2})", current_pos.0, current_pos.1, goal.0, goal.1); return None; }
        };
        let arrive_t = route.waypoints.last().map(|&(_, _, t)| t).unwrap_or(t);
        let travel = arrive_t - t;
        t = arrive_t;

        nodes.extend(route_to_move_nodes(&route, segment_idx));

        // 충전 액션 노드 없음 — 로봇이 ActionCharge를 처리하지 않음.
        // 충전구역 도착 후 IDLE로 대기. dwell 예약만 유지(충돌 회피용).
        let _ = planner::reserve_dwell(graph, &mut table, cart_id, goal, t, CHARGE_DOCK_DWELL);

        route_log.push(format!(
            "  → CHARGE ({:.2}, {:.2}) | 이동 {}초",
            goal.0, goal.1, travel
        ));
    }

    // node_id에 mission_id 접두사 → 미션 간 PK 충돌 방지
    for node in &mut nodes {
        node.node_id = format!("{}_{}", mission_id, node.node_id);
    }

    // DB INSERT
    let session_id = fms.session_id.load(std::sync::atomic::Ordering::Relaxed);
    if let Err(e) = mission_query::insert_mission(pool, &mission_id, session_id, cart_id, order_id, &nodes).await {
        eprintln!("미션 DB INSERT 실패 ({}): {}", mission_id, e);
        // 실패 시 예약 해제
        table.release(cart_id);
        return None;
    }

    println!(
        "[mission] {} | cart={} | 총 노드={} | 예상 소요={}초\n{}",
        mission_id, cart_id, nodes.len(), t,
        route_log.join("\n")
    );

    Some(MissionCommand {
        mission_id,
        nodes,
        cart_id,
        command_type: CommandType::CmdMission as i32,
    })
}
