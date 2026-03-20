mod cached_cart;
mod cart;
mod event_log;
pub mod flush;
pub mod map;
mod mission;
mod mission_ops;

pub use cached_cart::CachedCartState;
pub use cart::CartStateCache;
pub use event_log::{CartEventLog, EventType, cart_state_to_str, action_result_to_str, action_type_to_str};
pub use map::WarehouseMap;
pub use mission::{ActiveMissionMap, ActiveMission, ActiveNode};

use crate::planner::{WaypointGraph, ReservationTable};

use std::sync::Arc;
use std::sync::atomic::AtomicI32;
use std::time::Instant;
use tokio::sync::RwLock;

/// FMS 핵심 공유 상태
/// receiver, sender, web 모듈 모두 이 상태를 참조.
#[derive(Clone)]
pub struct FmsState {
    pub carts: Arc<RwLock<CartStateCache>>,
    pub missions: Arc<RwLock<ActiveMissionMap>>,
    pub event_buffer: Arc<RwLock<Vec<CartEventLog>>>,
    pub session_id: Arc<AtomicI32>, // 0 = 세션 없음
    pub map: Arc<WarehouseMap>,
    pub graph: Arc<WaypointGraph>,
    pub reservations: Arc<RwLock<ReservationTable>>,
    /// 서버 시작 시각 — 타임스텝 기준점
    pub started_at: Instant,
}

impl FmsState {
    pub fn new() -> Self {
        Self {
            carts: Arc::new(RwLock::new(CartStateCache::new())),
            missions: Arc::new(RwLock::new(ActiveMissionMap::new())),
            event_buffer: Arc::new(RwLock::new(Vec::new())),
            session_id: Arc::new(AtomicI32::new(0)),
            map: Arc::new(WarehouseMap::load()),
            graph: Arc::new(WaypointGraph::build()),
            reservations: Arc::new(RwLock::new(ReservationTable::new())),
            started_at: Instant::now(),
        }
    }

    /// 서버 시작 기준 현재 타임스텝 (초)
    pub fn now_t(&self) -> u32 {
        self.started_at.elapsed().as_secs() as u32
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
