use axum::{extract::State, http::StatusCode, response::IntoResponse, Json};

use crate::web::state::AppState;
use super::types::MissionSummary;

/// GET /api/dashboard/missions — 현재 세션 미션 상태별 집계
pub async fn get_missions(State(state): State<AppState>) -> impl IntoResponse {
    #[derive(sqlx::FromRow)]
    struct Row {
        pending: i64,
        in_progress: i64,
        completed: i64,
        failed: i64,
        aborted: i64,
    }

    let result = sqlx::query_as::<_, Row>(
        "SELECT
            COUNT(*) FILTER (WHERE status = 'PENDING')     AS pending,
            COUNT(*) FILTER (WHERE status = 'IN_PROGRESS') AS in_progress,
            COUNT(*) FILTER (WHERE status = 'COMPLETED')   AS completed,
            COUNT(*) FILTER (WHERE status = 'FAILED')      AS failed,
            COUNT(*) FILTER (WHERE status = 'ABORTED')     AS aborted
         FROM missions
         WHERE session_id = (SELECT MAX(session_id) FROM simulation_sessions)",
    )
    .fetch_one(&state.pool)
    .await;

    match result {
        Ok(r) => Json(MissionSummary {
            pending: r.pending,
            in_progress: r.in_progress,
            completed: r.completed,
            failed: r.failed,
            aborted: r.aborted,
            total: r.pending + r.in_progress + r.completed + r.failed + r.aborted,
        })
        .into_response(),
        Err(e) => {
            eprintln!("get_missions 쿼리 실패: {e}");
            StatusCode::INTERNAL_SERVER_ERROR.into_response()
        }
    }
}
