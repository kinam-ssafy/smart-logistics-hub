use axum::{extract::State, http::StatusCode, response::IntoResponse, Json};

use crate::web::state::AppState;
use super::types::MissionSummary;

/// GET /api/dashboard/missions — 현재 세션 미션 상태별 집계 + 부가 지표
pub async fn get_missions(State(state): State<AppState>) -> impl IntoResponse {
    #[derive(sqlx::FromRow)]
    struct Row {
        pending: i64,
        in_progress: i64,
        completed: i64,
        failed: i64,
        aborted: i64,
        avg_duration_sec: Option<f64>,
        pickup_failures: i64,
        path_blocked_events: i64,
        human_assist_pending: i64,
    }

    let result = sqlx::query_as::<_, Row>(
        "WITH sess AS (SELECT MAX(session_id) AS id FROM simulation_sessions), \
         m AS (SELECT * FROM missions WHERE session_id = (SELECT id FROM sess)) \
         SELECT \
            COUNT(*) FILTER (WHERE m.status = 'PENDING')     AS pending, \
            COUNT(*) FILTER (WHERE m.status = 'IN_PROGRESS') AS in_progress, \
            COUNT(*) FILTER (WHERE m.status = 'COMPLETED')   AS completed, \
            COUNT(*) FILTER (WHERE m.status = 'FAILED')      AS failed, \
            COUNT(*) FILTER (WHERE m.status = 'ABORTED')     AS aborted, \
            (AVG(EXTRACT(EPOCH FROM (m.completed_at - m.started_at))) \
                FILTER (WHERE m.completed_at IS NOT NULL AND m.started_at IS NOT NULL))::FLOAT8 \
                AS avg_duration_sec, \
            (SELECT COUNT(*) FROM mission_nodes n \
             JOIN m m2 ON n.mission_id = m2.mission_id \
             WHERE n.action = 'ACTION_PICKUP' AND n.status = 'FAILED') \
                AS pickup_failures, \
            (SELECT COUNT(*) FROM m m3 WHERE m3.status = 'FAILED') \
                AS path_blocked_events, \
            (SELECT COUNT(*) FROM mission_nodes n2 \
             JOIN m m4 ON n2.mission_id = m4.mission_id \
             WHERE n2.action = 'ACTION_HUMAN_ASSIST' AND n2.status IN ('PENDING', 'IN_PROGRESS')) \
                AS human_assist_pending \
         FROM m",
    )
    .fetch_one(&state.pool)
    .await;

    match result {
        Ok(r) => {
            let total = r.pending + r.in_progress + r.completed + r.failed + r.aborted;
            let success_rate = if total > 0 {
                (r.completed as f64 / total as f64 * 1000.0).round() / 1000.0
            } else {
                0.0
            };

            Json(MissionSummary {
                pending: r.pending,
                in_progress: r.in_progress,
                completed: r.completed,
                failed: r.failed,
                aborted: r.aborted,
                total,
                success_rate,
                avg_duration_sec: (r.avg_duration_sec.unwrap_or(0.0) * 10.0).round() / 10.0,
                pickup_failures: r.pickup_failures,
                path_blocked_events: r.path_blocked_events,
                human_assist_pending: r.human_assist_pending,
            })
            .into_response()
        }
        Err(e) => {
            eprintln!("get_missions 쿼리 실패: {e}");
            StatusCode::INTERNAL_SERVER_ERROR.into_response()
        }
    }
}
