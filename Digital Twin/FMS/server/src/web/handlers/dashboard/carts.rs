use axum::{extract::State, http::StatusCode, response::IntoResponse, Json};

use crate::web::state::AppState;
use super::types::CartStatus;

/// GET /api/dashboard/carts — 전체 카트 현재 상태
pub async fn get_carts(State(state): State<AppState>) -> impl IntoResponse {
    let result = sqlx::query_as::<_, CartStatus>(
        "SELECT cart_id, state, battery_level, current_x, current_y, current_mission_id
         FROM carts
         ORDER BY cart_id",
    )
    .fetch_all(&state.pool)
    .await;

    match result {
        Ok(rows) => Json(rows).into_response(),
        Err(e) => {
            eprintln!("get_carts 쿼리 실패: {e}");
            StatusCode::INTERNAL_SERVER_ERROR.into_response()
        }
    }
}
