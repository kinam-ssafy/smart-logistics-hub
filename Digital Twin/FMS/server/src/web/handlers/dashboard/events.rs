use axum::{extract::State, http::StatusCode, response::IntoResponse, Json};
use serde::Serialize;

use crate::web::state::AppState;

#[derive(Serialize)]
pub struct MissionEventItem {
    pub id: String,
    pub event: String,
    pub mission_id: String,
    pub cart_id: i32,
    pub order_id: Option<i32>,
    pub node_id: Option<String>,
    pub action: Option<String>,
    pub result: Option<String>,
    pub timestamp: String,
}

#[derive(sqlx::FromRow)]
struct Row {
    log_id: i64,
    cart_id: i32,
    event_type: String,
    current_mission_id: Option<String>,
    last_node_id: Option<String>,
    last_action_result: Option<String>,
    recorded_at: String,
    order_id: Option<i32>,
}

/// GET /api/dashboard/events — 최근 미션 이벤트 (최대 30건)
pub async fn get_events(State(state): State<AppState>) -> impl IntoResponse {
    let result = sqlx::query_as::<_, Row>(
        "SELECT l.log_id, l.cart_id, l.event_type, \
                l.current_mission_id, l.last_node_id, l.last_action_result, \
                TO_CHAR(l.recorded_at, 'YYYY-MM-DD\"T\"HH24:MI:SS\"Z\"') AS recorded_at, \
                m.order_id \
         FROM cart_status_log l \
         LEFT JOIN missions m ON l.current_mission_id = m.mission_id \
         WHERE l.session_id = (SELECT MAX(session_id) FROM simulation_sessions) \
           AND l.event_type IN ('MISSION_COMPLETE', 'MISSION_ABORT', 'ACTION_RESULT', 'NODE_ARRIVED') \
         ORDER BY l.recorded_at DESC \
         LIMIT 30",
    )
    .fetch_all(&state.pool)
    .await;

    match result {
        Ok(rows) => {
            let events: Vec<MissionEventItem> = rows
                .into_iter()
                .map(|r| {
                    let event = match r.event_type.as_str() {
                        "MISSION_COMPLETE" => "MISSION_COMPLETED".to_string(),
                        "MISSION_ABORT" => "MISSION_FAILED".to_string(),
                        "NODE_ARRIVED" => "NODE_COMPLETED".to_string(),
                        "ACTION_RESULT" => {
                            if r.last_action_result.as_deref() == Some("RESULT_SUCCESS") {
                                "NODE_COMPLETED".to_string()
                            } else {
                                "NODE_FAILED".to_string()
                            }
                        }
                        other => other.to_string(),
                    };

                    // action 추출: last_node_id에서 pick/drop 등 추론
                    let action = r.last_node_id.as_ref().and_then(|nid| {
                        if nid.contains("pick") { Some("ACTION_PICKUP".to_string()) }
                        else if nid.contains("drop") { Some("ACTION_DROPOFF".to_string()) }
                        else if nid.contains("charge") { Some("ACTION_CHARGE".to_string()) }
                        else { None }
                    });

                    MissionEventItem {
                        id: format!("e{}", r.log_id),
                        event,
                        mission_id: r.current_mission_id.unwrap_or_default(),
                        cart_id: r.cart_id,
                        order_id: r.order_id,
                        node_id: r.last_node_id,
                        action,
                        result: r.last_action_result,
                        timestamp: r.recorded_at,
                    }
                })
                .collect();

            Json(events).into_response()
        }
        Err(e) => {
            eprintln!("get_events 쿼리 실패: {e}");
            StatusCode::INTERNAL_SERVER_ERROR.into_response()
        }
    }
}
