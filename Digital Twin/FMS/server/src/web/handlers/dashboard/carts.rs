use axum::{extract::State, http::StatusCode, response::IntoResponse, Json};

use crate::web::state::AppState;
use super::types::{CartsResponse, CartSummaryResponse, CartItemResponse};

#[derive(sqlx::FromRow)]
struct CartRow {
    cart_id: i32,
    state: String,
    battery_level: f64,
    current_mission_id: Option<String>,
    missions_completed: i64,
}

/// GET /api/dashboard/carts — 전체 카트 현재 상태 + 요약
pub async fn get_carts(State(state): State<AppState>) -> impl IntoResponse {
    let result = sqlx::query_as::<_, CartRow>(
        "SELECT c.cart_id, c.state, c.battery_level, c.current_mission_id, \
                COALESCE(mc.cnt, 0) AS missions_completed \
         FROM carts c \
         LEFT JOIN ( \
             SELECT cart_id, COUNT(*) AS cnt \
             FROM missions \
             WHERE status = 'COMPLETED' \
               AND session_id = (SELECT MAX(session_id) FROM simulation_sessions) \
             GROUP BY cart_id \
         ) mc ON c.cart_id = mc.cart_id \
         ORDER BY c.cart_id",
    )
    .fetch_all(&state.pool)
    .await;

    match result {
        Ok(rows) => {
            let total = rows.len() as i64;
            let mut idle: i64 = 0;
            let mut moving: i64 = 0;
            let mut working: i64 = 0;
            let mut charging: i64 = 0;
            let mut error: i64 = 0;
            let mut battery_sum: f64 = 0.0;

            let carts: Vec<CartItemResponse> = rows
                .iter()
                .map(|r| {
                    match r.state.as_str() {
                        "CART_STATE_IDLE" => idle += 1,
                        "CART_STATE_MOVING" | "CART_STATE_AVOIDING" => moving += 1,
                        "CART_STATE_WORKING" => working += 1,
                        "CART_STATE_CHARGING" => charging += 1,
                        "CART_STATE_ERROR" => error += 1,
                        _ => {}
                    }
                    battery_sum += r.battery_level;

                    CartItemResponse {
                        cart_id: r.cart_id,
                        state: r.state.clone(),
                        battery_level: r.battery_level,
                        current_mission_id: r.current_mission_id.clone(),
                        missions_completed: r.missions_completed,
                    }
                })
                .collect();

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
        Err(e) => {
            eprintln!("get_carts 쿼리 실패: {e}");
            StatusCode::INTERNAL_SERVER_ERROR.into_response()
        }
    }
}
