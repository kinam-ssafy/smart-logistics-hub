use axum::{extract::State, response::IntoResponse, Json};
use serde::Serialize;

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
pub async fn get_alerts(State(state): State<AppState>) -> impl IntoResponse {
    let mut alerts: Vec<AlertItem> = Vec::new();
    let mut id_seq: u32 = 0;

    // 1) 카트 상태 기반 알림: ERROR 상태, 저배터리
    #[derive(sqlx::FromRow)]
    struct CartRow {
        cart_id: i32,
        state: String,
        battery_level: f64,
    }

    if let Ok(carts) = sqlx::query_as::<_, CartRow>(
        "SELECT cart_id, state, battery_level FROM carts ORDER BY cart_id",
    )
    .fetch_all(&state.pool)
    .await
    {
        let now = chrono::Utc::now().format("%Y-%m-%dT%H:%M:%SZ").to_string();

        for c in &carts {
            if c.state == "CART_STATE_ERROR" {
                id_seq += 1;
                alerts.push(AlertItem {
                    id: format!("a{id_seq}"),
                    severity: "CRITICAL".to_string(),
                    alert_type: "CART_ERROR".to_string(),
                    cart_id: Some(c.cart_id),
                    message: format!("카트 {}: 오류 상태 — 점검 필요", c.cart_id),
                    timestamp: now.clone(),
                });
            }
            if c.battery_level < 15.0 {
                id_seq += 1;
                alerts.push(AlertItem {
                    id: format!("a{id_seq}"),
                    severity: "WARNING".to_string(),
                    alert_type: "BATTERY_LOW".to_string(),
                    cart_id: Some(c.cart_id),
                    message: format!(
                        "카트 {}: 배터리 {:.0}% — 즉시 충전 필요",
                        c.cart_id, c.battery_level
                    ),
                    timestamp: now.clone(),
                });
            } else if c.battery_level < 40.0 && c.state != "CART_STATE_CHARGING" {
                id_seq += 1;
                alerts.push(AlertItem {
                    id: format!("a{id_seq}"),
                    severity: "INFO".to_string(),
                    alert_type: "BATTERY_LOW".to_string(),
                    cart_id: Some(c.cart_id),
                    message: format!(
                        "카트 {}: 배터리 {:.0}% — 충전 권장",
                        c.cart_id, c.battery_level
                    ),
                    timestamp: now.clone(),
                });
            }
        }
    }

    // 2) 최근 실패 이벤트 기반 알림
    #[derive(sqlx::FromRow)]
    struct FailRow {
        cart_id: i32,
        last_action_result: Option<String>,
        last_node_id: Option<String>,
        recorded_at: String,
    }

    if let Ok(fails) = sqlx::query_as::<_, FailRow>(
        "SELECT cart_id, last_action_result, last_node_id, \
                TO_CHAR(recorded_at, 'YYYY-MM-DD\"T\"HH24:MI:SS\"Z\"') AS recorded_at \
         FROM cart_status_log \
         WHERE session_id = (SELECT MAX(session_id) FROM simulation_sessions) \
           AND event_type = 'ACTION_RESULT' \
           AND last_action_result IS NOT NULL \
           AND last_action_result != 'RESULT_SUCCESS' \
         ORDER BY recorded_at DESC \
         LIMIT 10",
    )
    .fetch_all(&state.pool)
    .await
    {
        for f in fails {
            id_seq += 1;
            let result_str = f.last_action_result.as_deref().unwrap_or("UNKNOWN");
            let (severity, alert_type, msg) = match result_str {
                "RESULT_PICKUP_FAILED" => (
                    "WARNING",
                    "PICKUP_FAILED",
                    format!(
                        "카트 {}: {} 피킹 실패",
                        f.cart_id,
                        f.last_node_id.as_deref().unwrap_or("?")
                    ),
                ),
                "RESULT_PATH_BLOCKED" => (
                    "WARNING",
                    "PATH_BLOCKED",
                    format!("카트 {}: 경로 차단 — 회피 기동 중", f.cart_id),
                ),
                _ => (
                    "WARNING",
                    "CART_ERROR",
                    format!("카트 {}: {}", f.cart_id, result_str),
                ),
            };

            alerts.push(AlertItem {
                id: format!("a{id_seq}"),
                severity: severity.to_string(),
                alert_type: alert_type.to_string(),
                cart_id: Some(f.cart_id),
                message: msg,
                timestamp: f.recorded_at,
            });
        }
    }

    // 3) 휴먼 어시스트 대기 노드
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
        let now = chrono::Utc::now().format("%Y-%m-%dT%H:%M:%SZ").to_string();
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
