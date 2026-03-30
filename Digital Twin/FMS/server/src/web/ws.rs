use axum::{
    extract::{State, WebSocketUpgrade, ws::{Message, WebSocket}},
    response::IntoResponse,
};
use serde::Serialize;

use super::state::AppState;
use crate::state::{cart_state_to_str, action_result_to_str};

/// 클라이언트(useRobotWebSocket)가 기대하는 메시지 래퍼
/// { "type": "cart_status", "data": { ... } }
#[derive(Serialize)]
struct WsEnvelope<'a, T: Serialize> {
    #[serde(rename = "type")]
    msg_type: &'a str,
    data: T,
}

/// WebSocket으로 내려보낼 CartStatus 데이터
/// state, last_action_result를 정수 → 문자열로 변환하여 전송
#[derive(Serialize)]
struct CartStatusMsg {
    cart_id: i32,
    x: f32,
    y: f32,
    yaw: f32,
    state: String,
    battery_level: f32,
    current_mission_id: String,
    last_processed_node_id: String,
    last_action_result: String,
    timestamp_secs: Option<i64>,
}

/// GET /ws/carts — WebSocket upgrade 핸들러
pub async fn ws_cart_handler(
    ws: WebSocketUpgrade,
    State(state): State<AppState>,
) -> impl IntoResponse {
    ws.on_upgrade(move |socket| handle_cart_socket(socket, state))
}

async fn handle_cart_socket(mut socket: WebSocket, state: AppState) {
    let mut rx = state.web.cart_tx.subscribe();

    while let Ok(status) = rx.recv().await {
        let data = CartStatusMsg {
            cart_id: status.cart_id,
            x: status.x,
            y: status.y,
            yaw: status.yaw,
            state: cart_state_to_str(status.state).to_string(),
            battery_level: status.battery_level,
            current_mission_id: status.current_mission_id.clone(),
            last_processed_node_id: status.last_processed_node_id.clone(),
            last_action_result: action_result_to_str(status.last_action_result).to_string(),
            timestamp_secs: status.timestamp.as_ref().map(|t| t.seconds),
        };

        let envelope = WsEnvelope { msg_type: "cart_status", data };

        let json = match serde_json::to_string(&envelope) {
            Ok(j) => j,
            Err(_) => continue,
        };

        if socket.send(Message::Text(json.into())).await.is_err() {
            break; // 클라이언트 연결 끊김
        }
    }
}
