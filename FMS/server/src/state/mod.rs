mod cached_cart;
mod cart;
mod mission;
mod mission_ops;

pub use cached_cart::CachedCartState;
pub use cart::CartStateCache;
pub use mission::{ActiveMissionMap, ActiveMission, ActiveNode};

use std::sync::Arc;
use tokio::sync::RwLock;

/// FMS 핵심 공유 상태
/// receiver, sender, web 모듈 모두 이 상태를 참조.
#[derive(Clone)]
pub struct FleetState {
    pub carts: Arc<RwLock<CartStateCache>>,
    pub missions: Arc<RwLock<ActiveMissionMap>>,
}

impl FleetState {
    pub fn new() -> Self {
        Self {
            carts: Arc::new(RwLock::new(CartStateCache::new())),
            missions: Arc::new(RwLock::new(ActiveMissionMap::new())),
        }
    }
}

impl Default for FleetState {
    fn default() -> Self {
        Self::new()
    }
}
