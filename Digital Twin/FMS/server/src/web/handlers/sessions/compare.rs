use axum::{extract::{Query, State}, http::StatusCode, response::IntoResponse, Json};

use crate::web::state::AppState;
use super::queries::{fetch_session, fetch_session_stats};
use super::types::{CompareQuery, SessionCompareRow};

/// GET /api/sessions/compare?ids=1,2,3 — 복수 세션 지표 비교
pub async fn compare_sessions(
    State(state): State<AppState>,
    Query(q): Query<CompareQuery>,
) -> impl IntoResponse {
    let ids: Vec<i32> = q.ids
        .split(',')
        .filter_map(|s| s.trim().parse().ok())
        .collect();

    if ids.is_empty() {
        return StatusCode::BAD_REQUEST.into_response();
    }

    let mut results: Vec<SessionCompareRow> = Vec::with_capacity(ids.len());

    for id in ids {
        let session = match fetch_session(&state.pool, id).await {
            Ok(Some(s)) => s,
            Ok(None) => continue, // 없는 ID는 건너뜀
            Err(e) => {
                eprintln!("compare_sessions 세션 조회 실패 (id={id}): {e}");
                return StatusCode::INTERNAL_SERVER_ERROR.into_response();
            }
        };

        let stats = match fetch_session_stats(&state.pool, id).await {
            Ok(s) => s,
            Err(_) => return StatusCode::INTERNAL_SERVER_ERROR.into_response(),
        };

        results.push(SessionCompareRow {
            session_id: session.session_id,
            name: session.name,
            status: session.status,
            started_at: session.started_at,
            finished_at: session.finished_at,
            orders: stats.orders,
            missions: stats.missions,
            total_events: stats.total_events,
        });
    }

    Json(results).into_response()
}
