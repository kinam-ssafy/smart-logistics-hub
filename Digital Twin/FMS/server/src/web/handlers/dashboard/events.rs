use std::collections::{HashMap, HashSet};
use axum::{extract::State, response::IntoResponse, Json};
use chrono::DateTime;
use serde::Serialize;

use crate::state::{CartEventLog, EventType};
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
struct OrderRow {
    mission_id: String,
    order_id: Option<i32>,
}

/// GET /api/dashboard/events — 실시간 미션 이벤트 (in-memory 버퍼 기반, 최대 30건)
/// cart_status_log는 세션 종료 시에만 DB에 기록되므로, 실행 중에는 메모리 버퍼를 직접 읽음.
pub async fn get_events(State(state): State<AppState>) -> impl IntoResponse {
    // 1) 관련 이벤트 수집 — lock을 잠깐만 보유 후 즉시 해제
    let relevant: Vec<CartEventLog> = {
        let buf = state.fms.event_buffer.read().await;
        buf.iter()
            .filter(|e| matches!(
                e.event_type,
                EventType::MissionComplete | EventType::MissionAbort
                | EventType::ActionResult | EventType::NodeArrived
            ))
            .rev()
            .take(30)
            .cloned()
            .collect()
    };

    // 2) mission_id → order_id 조회 (배치)
    let mission_ids: Vec<String> = relevant.iter()
        .filter(|e| !e.current_mission_id.is_empty())
        .map(|e| e.current_mission_id.clone())
        .collect::<HashSet<_>>()
        .into_iter()
        .collect();

    let order_map: HashMap<String, i32> = if mission_ids.is_empty() {
        HashMap::new()
    } else {
        sqlx::query_as::<_, OrderRow>(
            "SELECT mission_id, order_id FROM missions WHERE mission_id = ANY($1)",
        )
        .bind(&mission_ids[..])
        .fetch_all(&state.pool)
        .await
        .unwrap_or_default()
        .into_iter()
        .filter_map(|r| r.order_id.map(|oid| (r.mission_id, oid)))
        .collect()
    };

    // 3) 응답 빌드
    let events: Vec<MissionEventItem> = relevant.iter()
        .enumerate()
        .map(|(i, e)| {
            let event = match e.event_type {
                EventType::MissionComplete => "MISSION_COMPLETED",
                EventType::MissionAbort   => "MISSION_FAILED",
                EventType::NodeArrived    => "NODE_COMPLETED",
                EventType::ActionResult   => {
                    if e.last_action_result == "RESULT_SUCCESS" { "NODE_COMPLETED" } else { "NODE_FAILED" }
                }
                _ => "UNKNOWN",
            };

            let action = if e.last_node_id.contains("pick") {
                Some("ACTION_PICKUP".to_string())
            } else if e.last_node_id.contains("drop") {
                Some("ACTION_DROPOFF".to_string())
            } else if e.last_node_id.contains("charge") {
                Some("ACTION_CHARGE".to_string())
            } else {
                None
            };

            let dt: DateTime<chrono::Utc> = e.recorded_at.into();
            let timestamp = dt.format("%Y-%m-%dT%H:%M:%SZ").to_string();

            MissionEventItem {
                id: format!("e{i}"),
                event: event.to_string(),
                mission_id: e.current_mission_id.clone(),
                cart_id: e.cart_id,
                order_id: order_map.get(&e.current_mission_id).copied(),
                node_id: if e.last_node_id.is_empty() { None } else { Some(e.last_node_id.clone()) },
                action,
                result: if e.last_action_result.is_empty() { None } else { Some(e.last_action_result.clone()) },
                timestamp,
            }
        })
        .collect();

    Json(events).into_response()
}
