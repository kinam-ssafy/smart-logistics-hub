use axum::{
    extract::{State, WebSocketUpgrade, ws::{Message, WebSocket}},
    response::IntoResponse,
};
use serde::Serialize;

use super::state::AppState;

/// WebSocket으로 내려보낼 CartStatus JSON 형식
#[derive(Serialize)]
struct CartStatusMsg {
    cart_id: i32,
    x: f32,
    y: f32,
    yaw: f32,
    state: i32,
    battery_level: f32,
    current_mission_id: String,
    last_processed_node_id: String,
    last_action_result: i32,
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
        let msg = CartStatusMsg {
            cart_id: status.cart_id,
            x: status.x,
            y: status.y,
            yaw: status.yaw,
            state: status.state,
            battery_level: status.battery_level,
            current_mission_id: status.current_mission_id.clone(),
            last_processed_node_id: status.last_processed_node_id.clone(),
            last_action_result: status.last_action_result,
            timestamp_secs: status.timestamp.as_ref().map(|t| t.seconds),
        };

        let json = match serde_json::to_string(&msg) {
            Ok(j) => j,
            Err(_) => continue,
        };

        if socket.send(Message::Text(json.into())).await.is_err() {
            break; // 클라이언트 연결 끊김
        }
    }
}
