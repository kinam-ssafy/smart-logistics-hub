use axum::{routing::get, Router, Json};
use axum::extract::State;
use serde_json::{json, Value};

use super::state::AppState;
use super::ws::ws_cart_handler;
use super::handlers::sessions::{list_sessions, get_session_result, compare_sessions};
use super::handlers::dashboard::{get_orders, get_missions, get_carts, get_inventory};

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
        .with_state(state)
}
