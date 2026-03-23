use axum::{extract::State, http::StatusCode, response::IntoResponse, Json};

use crate::web::state::AppState;
use super::types::SessionRow;

/// GET /api/sessions — 전체 세션 목록 (최신순)
pub async fn list_sessions(State(state): State<AppState>) -> impl IntoResponse {
    let rows = sqlx::query_as::<_, SessionRow>(
        "SELECT session_id, name, description, params, result_summary, status, started_at, finished_at
         FROM simulation_sessions
         ORDER BY started_at DESC",
    )
    .fetch_all(&state.pool)
    .await;

    match rows {
        Ok(sessions) => Json(sessions).into_response(),
        Err(e) => {
            eprintln!("list_sessions 쿼리 실패: {e}");
            StatusCode::INTERNAL_SERVER_ERROR.into_response()
        }
    }
}
