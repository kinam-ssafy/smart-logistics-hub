use axum::{routing::get, Router};

use super::state::AppState;
use super::ws::ws_cart_handler;
use super::handlers::sessions::{list_sessions, get_session_result, compare_sessions};
use super::handlers::dashboard::{get_orders, get_missions, get_carts, get_inventory};

pub fn build_router(state: AppState) -> Router {
    Router::new()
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
