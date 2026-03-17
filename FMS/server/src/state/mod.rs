mod cached_cart;
mod cart;
mod event_log;
pub mod flush;
mod mission;
mod mission_ops;

pub use cached_cart::CachedCartState;
pub use cart::CartStateCache;
pub use event_log::{CartEventLog, EventType, cart_state_to_str, action_result_to_str, action_type_to_str};
pub use mission::{ActiveMissionMap, ActiveMission, ActiveNode};

use std::sync::Arc;
use std::sync::atomic::AtomicI32;
use tokio::sync::RwLock;

/// FMS 핵심 공유 상태
/// receiver, sender, web 모듈 모두 이 상태를 참조.
#[derive(Clone)]
pub struct FmsState {
    pub carts: Arc<RwLock<CartStateCache>>,
    pub missions: Arc<RwLock<ActiveMissionMap>>,
    pub event_buffer: Arc<RwLock<Vec<CartEventLog>>>,
    pub session_id: Arc<AtomicI32>, // 0 = 세션 없음
}

impl FmsState {
    pub fn new() -> Self {
        Self {
            carts: Arc::new(RwLock::new(CartStateCache::new())),
            missions: Arc::new(RwLock::new(ActiveMissionMap::new())),
            event_buffer: Arc::new(RwLock::new(Vec::new())),
            session_id: Arc::new(AtomicI32::new(0)),
        }
    }

    /// 이벤트 버퍼에 로그 추가
    pub async fn push_event(&self, event: CartEventLog) {
        self.event_buffer.write().await.push(event);
    }

    /// 버퍼에 쌓인 이벤트를 모두 꺼냄 (flush용)
    pub async fn drain_events(&self) -> Vec<CartEventLog> {
        let mut buf = self.event_buffer.write().await;
        std::mem::take(&mut *buf)
    }
}

impl Default for FmsState {
    fn default() -> Self {
        Self::new()
    }
}
