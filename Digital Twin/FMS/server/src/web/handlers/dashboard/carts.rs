use std::collections::HashMap;
use axum::{extract::State, response::IntoResponse, Json};

use crate::state::cart_state_to_str;
use crate::web::state::AppState;
use super::types::{CartsResponse, CartSummaryResponse, CartItemResponse};

#[derive(sqlx::FromRow)]
struct McRow {
    cart_id: i32,
    cnt: i64,
}

/// GET /api/dashboard/carts — 전체 카트 현재 상태 + 요약
/// DB carts 테이블이 아닌 실시간 in-memory 캐시(fms.carts)에서 읽음.
pub async fn get_carts(State(state): State<AppState>) -> impl IntoResponse {
    // 1) 실시간 카트 상태 — in-memory 캐시에서 읽기 (lock 즉시 해제)
    let entries: Vec<(i32, String, f32, String)> = {
        let carts = state.fms.carts.read().await;
        carts.entries.iter()
            .map(|(&cart_id, c)| (
                cart_id,
                cart_state_to_str(c.state).to_string(),
                c.battery_level,
                c.current_mission_id.clone(),
            ))
            .collect()
    };

    // 2) 완료 미션 수 — missions 테이블은 미션 완료 시 즉시 UPDATE됨
    let mc_map: HashMap<i32, i64> = sqlx::query_as::<_, McRow>(
        "SELECT cart_id, COUNT(*) AS cnt \
         FROM missions \
         WHERE status = 'COMPLETED' \
           AND session_id = (SELECT MAX(session_id) FROM simulation_sessions) \
         GROUP BY cart_id",
    )
    .fetch_all(&state.pool)
    .await
    .unwrap_or_default()
    .into_iter()
    .map(|r| (r.cart_id, r.cnt))
    .collect();

    let total = entries.len() as i64;
    let mut idle: i64 = 0;
    let mut moving: i64 = 0;
    let mut working: i64 = 0;
    let mut charging: i64 = 0;
    let mut error: i64 = 0;
    let mut battery_sum: f64 = 0.0;

    let mut carts: Vec<CartItemResponse> = entries.iter()
        .map(|(cart_id, state_str, battery, mission_id)| {
            match state_str.as_str() {
                "CART_STATE_IDLE" => idle += 1,
                "CART_STATE_MOVING" | "CART_STATE_AVOIDING" => moving += 1,
                "CART_STATE_WORKING" => working += 1,
                "CART_STATE_CHARGING" => charging += 1,
                "CART_STATE_ERROR" => error += 1,
                _ => {}
            }
            battery_sum += *battery as f64;

            CartItemResponse {
                cart_id: *cart_id,
                state: state_str.clone(),
                battery_level: *battery as f64,
                current_mission_id: if mission_id.is_empty() { None } else { Some(mission_id.clone()) },
                missions_completed: *mc_map.get(cart_id).unwrap_or(&0),
            }
        })
        .collect();

    carts.sort_by_key(|c| c.cart_id);

    let avg_battery = if total > 0 {
        (battery_sum / total as f64 * 10.0).round() / 10.0
    } else {
        0.0
    };

    Json(CartsResponse {
        summary: CartSummaryResponse {
            total,
            idle,
            moving,
            working,
            charging,
            error,
            avg_battery,
        },
        carts,
    })
    .into_response()
}
