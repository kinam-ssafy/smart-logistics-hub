use std::collections::HashMap;

/// 활성 미션 맵
/// 현재 진행 중인 미션을 메모리에서 관리.
/// 미션 생성 시 여기에 등록, 완료/실패 시 제거.
pub struct ActiveMissionMap {
    /// mission_id → 활성 미션 정보
    pub by_mission: HashMap<String, ActiveMission>,
    /// cart_id → 현재 활성 mission_id
    pub by_cart: HashMap<i32, String>,
}

pub struct ActiveMission {
    pub mission_id: String,
    pub cart_id: i32,
    pub order_id: Option<i32>,
    pub nodes: Vec<ActiveNode>,
    pub current_node_index: usize,
}

pub struct ActiveNode {
    pub node_id: String,
    pub target_x: f32,
    pub target_y: f32,
    pub action: i32,
    pub target_item: Option<String>,
    pub target_quantity: i32,
    pub target_floor: i32,
}

impl ActiveMissionMap {
    pub fn new() -> Self {
        Self {
            by_mission: HashMap::new(),
            by_cart: HashMap::new(),
        }
    }

    // 조작 메서드는 mission_ops.rs에 구현
}
