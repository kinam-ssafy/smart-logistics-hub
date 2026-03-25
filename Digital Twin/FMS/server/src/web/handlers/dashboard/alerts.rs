use axum::{extract::State, response::IntoResponse, Json};
use chrono::DateTime;
use serde::Serialize;

use crate::state::{cart_state_to_str, CartEventLog, EventType};
use crate::web::state::AppState;

#[derive(Serialize)]
pub struct AlertItem {
    pub id: String,
    pub severity: String,
    pub alert_type: String,
    pub cart_id: Option<i32>,
    pub message: String,
    pub timestamp: String,
}

/// GET /api/dashboard/alerts — 실시간 알림 (배터리 부족, 에러 카트, 피킹 실패 등)
/// 카트 상태와 실패 이벤트 모두 in-memory에서 읽음.
pub async fn get_alerts(State(state): State<AppState>) -> impl IntoResponse {
    let mut alerts: Vec<AlertItem> = Vec::new();
    let mut id_seq: u32 = 0;
    let now = chrono::Utc::now().format("%Y-%m-%dT%H:%M:%SZ").to_string();

    // 1) 카트 상태 기반 알림: ERROR 상태, 저배터리 — in-memory 캐시에서 읽기
    {
        let carts = state.fms.carts.read().await;
        let mut sorted_ids: Vec<i32> = carts.entries.keys().copied().collect();
        sorted_ids.sort();

        for cart_id in sorted_ids {
            let c = &carts.entries[&cart_id];
            let state_str = cart_state_to_str(c.state);

            if state_str == "CART_STATE_ERROR" {
                id_seq += 1;
                alerts.push(AlertItem {
                    id: format!("a{id_seq}"),
                    severity: "CRITICAL".to_string(),
                    alert_type: "CART_ERROR".to_string(),
                    cart_id: Some(cart_id),
                    message: format!("카트 {cart_id}: 오류 상태 — 점검 필요"),
                    timestamp: now.clone(),
                });
            }
            if c.battery_level < 15.0 {
                id_seq += 1;
                alerts.push(AlertItem {
                    id: format!("a{id_seq}"),
                    severity: "WARNING".to_string(),
                    alert_type: "BATTERY_LOW".to_string(),
                    cart_id: Some(cart_id),
                    message: format!("카트 {cart_id}: 배터리 {:.0}% — 즉시 충전 필요", c.battery_level),
                    timestamp: now.clone(),
                });
            } else if c.battery_level < 40.0 && state_str != "CART_STATE_CHARGING" {
                id_seq += 1;
                alerts.push(AlertItem {
                    id: format!("a{id_seq}"),
                    severity: "INFO".to_string(),
                    alert_type: "BATTERY_LOW".to_string(),
                    cart_id: Some(cart_id),
                    message: format!("카트 {cart_id}: 배터리 {:.0}% — 충전 권장", c.battery_level),
                    timestamp: now.clone(),
                });
            }
        }
    } // carts read lock 해제

    // 2) 최근 실패 이벤트 기반 알림 — in-memory 버퍼에서 읽기
    let fail_events: Vec<CartEventLog> = {
        let buf = state.fms.event_buffer.read().await;
        buf.iter()
            .filter(|e| {
                e.event_type == EventType::ActionResult
                    && !e.last_action_result.is_empty()
                    && e.last_action_result != "RESULT_SUCCESS"
            })
            .rev()
            .take(10)
            .cloned()
            .collect()
    };

    for f in fail_events {
        id_seq += 1;
        let (severity, alert_type, msg) = match f.last_action_result.as_str() {
            "RESULT_PICKUP_FAILED" => (
                "WARNING",
                "PICKUP_FAILED",
                format!("카트 {}: {} 피킹 실패", f.cart_id, f.last_node_id),
            ),
            "RESULT_PATH_BLOCKED" => (
                "WARNING",
                "PATH_BLOCKED",
                format!("카트 {}: 경로 차단 — 회피 기동 중", f.cart_id),
            ),
            other => (
                "WARNING",
                "CART_ERROR",
                format!("카트 {}: {}", f.cart_id, other),
            ),
        };

        let dt: DateTime<chrono::Utc> = f.recorded_at.into();
        alerts.push(AlertItem {
            id: format!("a{id_seq}"),
            severity: severity.to_string(),
            alert_type: alert_type.to_string(),
            cart_id: Some(f.cart_id),
            message: msg,
            timestamp: dt.format("%Y-%m-%dT%H:%M:%SZ").to_string(),
        });
    }

    // 3) 휴먼 어시스트 대기 노드 — mission_nodes는 DB에 즉시 INSERT됨
    #[derive(sqlx::FromRow)]
    struct HumanRow {
        cart_id: i32,
        node_id: String,
        mission_id: String,
    }

    if let Ok(ha_rows) = sqlx::query_as::<_, HumanRow>(
        "SELECT m.cart_id, n.node_id, n.mission_id \
         FROM mission_nodes n \
         JOIN missions m ON n.mission_id = m.mission_id \
         WHERE m.session_id = (SELECT MAX(session_id) FROM simulation_sessions) \
           AND n.action = 'ACTION_HUMAN_ASSIST' \
           AND n.status IN ('PENDING', 'IN_PROGRESS') \
         LIMIT 5",
    )
    .fetch_all(&state.pool)
    .await
    {
        for h in ha_rows {
            id_seq += 1;
            alerts.push(AlertItem {
                id: format!("a{id_seq}"),
                severity: "CRITICAL".to_string(),
                alert_type: "HUMAN_ASSIST_REQUIRED".to_string(),
                cart_id: Some(h.cart_id),
                message: format!(
                    "카트 {}: {} 휴먼 어시스트 필요 (미션 {})",
                    h.cart_id, h.node_id, h.mission_id
                ),
                timestamp: now.clone(),
            });
        }
    }

    Json(alerts).into_response()
}
