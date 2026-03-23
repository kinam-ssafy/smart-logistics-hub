use axum::{extract::{Path, State}, http::StatusCode, response::IntoResponse, Json};

use crate::web::state::AppState;
use super::queries::{fetch_session, fetch_session_stats};
use super::types::SessionResult;

/// GET /api/sessions/{id}/result — 세션 상세 + 집계 지표
pub async fn get_session_result(
    State(state): State<AppState>,
    Path(session_id): Path<i32>,
) -> impl IntoResponse {
    let session = match fetch_session(&state.pool, session_id).await {
        Ok(Some(s)) => s,
        Ok(None) => return StatusCode::NOT_FOUND.into_response(),
        Err(e) => {
            eprintln!("get_session_result 세션 조회 실패: {e}");
            return StatusCode::INTERNAL_SERVER_ERROR.into_response();
        }
    };

    let stats = match fetch_session_stats(&state.pool, session_id).await {
        Ok(s) => s,
        Err(_) => return StatusCode::INTERNAL_SERVER_ERROR.into_response(),
    };

    Json(SessionResult {
        session,
        orders: stats.orders,
        missions: stats.missions,
        total_events: stats.total_events,
    }).into_response()
}
