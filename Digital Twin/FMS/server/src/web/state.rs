use std::collections::VecDeque;
use std::sync::Arc;
use sqlx::PgPool;
use tokio::sync::{broadcast, Mutex};
use crate::proto::fms_v1::CartStatus;
use crate::state::FmsState;
use crate::sender::CommandRouter;

/// 웹 레이어 공유 상태
/// gRPC에서 수신한 데이터를 WebSocket 클라이언트에 브로드캐스트할 때 사용.
#[derive(Clone)]
pub struct WebState {
    /// CartStatus 브로드캐스트 채널 (gRPC 수신 → WebSocket 전달)
    pub cart_tx: broadcast::Sender<CartStatus>,
}

impl WebState {
    pub fn new() -> Self {
        let (cart_tx, _) = broadcast::channel(256);
        Self { cart_tx }
    }
}

impl Default for WebState {
    fn default() -> Self {
        Self::new()
    }
}

/// axum 핸들러 공유 상태 — REST API + WebSocket 모두 사용
#[derive(Clone)]
pub struct AppState {
    pub pool: PgPool,
    pub web: WebState,
    pub fms: FmsState,
    pub router: CommandRouter,
    /// TTS 대기열 — 라즈베리 파이가 GET /api/tts/pending 으로 폴링하여 소비
    pub tts_queue: Arc<Mutex<VecDeque<String>>>,
}

impl AppState {
    pub fn new(pool: PgPool, web: WebState, fms: FmsState, router: CommandRouter) -> Self {
        Self {
            pool,
            web,
            fms,
            router,
            tts_queue: Arc::new(Mutex::new(VecDeque::new())),
        }
    }
}
