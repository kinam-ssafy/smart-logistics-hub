use axum::{extract::State, http::StatusCode, response::IntoResponse, Json};

use crate::web::state::AppState;
use super::types::OrderSummary;

/// GET /api/dashboard/orders — 현재 세션 주문 상태별 집계
pub async fn get_orders(State(state): State<AppState>) -> impl IntoResponse {
    #[derive(sqlx::FromRow)]
    struct Row {
        pending: i64,
        processing: i64,
        fulfilled: i64,
        cancelled: i64,
    }

    let result = sqlx::query_as::<_, Row>(
        "SELECT
            COUNT(*) FILTER (WHERE status = 'PENDING')    AS pending,
            COUNT(*) FILTER (WHERE status = 'PROCESSING') AS processing,
            COUNT(*) FILTER (WHERE status = 'FULFILLED')  AS fulfilled,
            COUNT(*) FILTER (WHERE status = 'CANCELLED')  AS cancelled
         FROM orders
         WHERE session_id = (SELECT MAX(session_id) FROM simulation_sessions)",
    )
    .fetch_one(&state.pool)
    .await;

    match result {
        Ok(r) => Json(OrderSummary {
            pending: r.pending,
            processing: r.processing,
            fulfilled: r.fulfilled,
            cancelled: r.cancelled,
            total: r.pending + r.processing + r.fulfilled + r.cancelled,
        })
        .into_response(),
        Err(e) => {
            eprintln!("get_orders 쿼리 실패: {e}");
            StatusCode::INTERNAL_SERVER_ERROR.into_response()
        }
    }
}
