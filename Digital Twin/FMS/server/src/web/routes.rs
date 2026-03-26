use axum::{routing::{get, post}, Router, Json};
use axum::extract::State;
use axum::http::{self, HeaderValue};
use serde_json::{json, Value};
use tower_http::cors::{CorsLayer, AllowOrigin};
use axum::extract::Path;
use serde::Deserialize;
use crate::proto::fms_v1::{MissionCommand, CommandType, MissionNode, ActionType};

use super::state::AppState;
use super::ws::ws_cart_handler;
use super::handlers::sessions::{list_sessions, get_session_result, compare_sessions};
use super::handlers::dashboard::{get_orders, get_missions, get_carts, get_inventory, get_active_paths, get_events, get_alerts};
use super::handlers::voice::{post_voice, get_voice_logs, post_tts, get_tts_pending};
use super::handlers::debug::debug_plan;

async fn health(State(state): State<AppState>) -> Json<Value> {
    let db_ok = sqlx::query_scalar::<_, i32>("SELECT 1")
        .fetch_one(&state.pool)
        .await
        .is_ok();
    Json(json!({
        "status": if db_ok { "ok" } else { "degraded" },
        "db": db_ok,
        "grpc_port": 8001,
        "web_port": 8080
    }))
}

#[derive(Deserialize)]
pub struct TestMoveReq {
    pub x: f32,
    pub y: f32,
}

async fn test_command(
    State(state): State<AppState>,
    Path(cart_id): Path<i32>,
    Json(body): Json<TestMoveReq>,
) -> Json<Value> {
    let node = MissionNode {
        node_id: "test_node_01".to_string(),
        target_x: body.x,
        target_y: body.y,
        action: ActionType::ActionNone as i32,
        target_item: "".to_string(),
        target_quantity: 0,
        target_floor: 0,
    };

    let cmd = MissionCommand {
        mission_id: "test_mission_999".to_string(),
        nodes: vec![node],
        cart_id,
        command_type: CommandType::CmdMission as i32,
    };
    let success = state.router.send_to_cart(cart_id, cmd).await;
    Json(json!({ 
        "success": success, 
        "cart_id": cart_id, 
        "message": format!("Move command to ({}, {}) sent", body.x, body.y)
    }))
}

fn cors_layer() -> CorsLayer {
    let origin = std::env::var("CORS_ORIGIN")
        .unwrap_or_else(|_| "http://localhost:3000".to_string());

    let origins: Vec<HeaderValue> = origin
        .split(',')
        .filter_map(|s| s.trim().parse().ok())
        .collect();

    CorsLayer::new()
        .allow_origin(AllowOrigin::list(origins))
        .allow_methods([http::Method::GET, http::Method::POST])
        .allow_headers([http::header::CONTENT_TYPE])
}

pub fn build_router(state: AppState) -> Router {
    Router::new()
        // Health check
        .route("/health", get(health))
        // WebSocket
        .route("/ws/carts", get(ws_cart_handler))
        // 세션 API
        .route("/api/sessions", get(list_sessions))
        .route("/api/sessions/compare", get(compare_sessions))
        .route("/api/sessions/{id}/result", get(get_session_result))
        // 대시보드 API
        .route("/api/dashboard/orders", get(get_orders))
        .route("/api/dashboard/missions", get(get_missions))
        .route("/api/dashboard/carts", get(get_carts))
        .route("/api/dashboard/inventory", get(get_inventory))
        .route("/api/dashboard/events", get(get_events))
        .route("/api/dashboard/alerts", get(get_alerts))
        // 활성 미션 경로
        .route("/api/missions/active", get(get_active_paths))
        // 음성 로그 API
        .route("/api/voice", post(post_voice))
        .route("/api/voice/logs", get(get_voice_logs))
        // TTS 큐 API (라즈베리 파이 폴링)
        .route("/api/tts", post(post_tts))
        .route("/api/tts/pending", get(get_tts_pending))
        // 디버그: 경로 계획 테스트
        .route("/api/debug/plan", post(debug_plan))
        // 테스트용 gRPC 메시지 전송 API
        .route("/api/test/command/{cart_id}", post(test_command))
        .layer(cors_layer())
        .with_state(state)
}
