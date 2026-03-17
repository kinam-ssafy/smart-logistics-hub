use axum::{routing::get, Router};

use super::state::WebState;
use super::ws::ws_cart_handler;

pub fn build_router(web: WebState) -> Router {
    Router::new()
        .route("/ws/carts", get(ws_cart_handler))
        .with_state(web)
}
