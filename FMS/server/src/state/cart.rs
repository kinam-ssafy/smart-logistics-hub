use std::collections::HashMap;

/// 카트별 마지막 수신 상태 캐시
/// CartStatus 수신 시 여기와 비교하여 변화 감지.
pub struct CartStateCache {
    /// cart_id → 마지막 상태
    pub entries: HashMap<i32, CachedCartState>,
}

pub struct CachedCartState {
    pub x: f32,
    pub y: f32,
    pub yaw: f32,
    pub state: i32,
    pub battery_level: f32,
    pub current_mission_id: String,
    pub last_processed_node_id: String,
    pub last_action_result: i32,
}

impl CartStateCache {
    pub fn new() -> Self {
        Self {
            entries: HashMap::new(),
        }
    }

    // TODO: 변화 감지 메서드
    //  - has_state_changed(cart_id, new_status) -> bool
    //  - has_node_changed(cart_id, new_node_id) -> bool
    //  - update(cart_id, new_status)
}
