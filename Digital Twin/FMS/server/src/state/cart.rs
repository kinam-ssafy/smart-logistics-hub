use std::collections::HashMap;
use crate::proto::fms_v1::CartStatus;
use super::cached_cart::CachedCartState;

/// 카트별 마지막 수신 상태 캐시
pub struct CartStateCache {
    pub entries: HashMap<i32, CachedCartState>,
}

impl CartStateCache {
    pub fn new() -> Self {
        Self { entries: HashMap::new() }
    }

    /// CartStatus를 받아 해당 카트의 캐시를 최신 상태로 덮어씀.
    /// 이전 state 값을 반환 (첫 수신이면 None).
    pub fn update(&mut self, status: &CartStatus) -> Option<i32> {
        let prev = self.entries.get(&status.cart_id).map(|c| c.state);
        self.entries.insert(status.cart_id, CachedCartState::from(status));
        prev
    }

    /// 캐시에 저장된 상태와 새 상태가 다른지 확인.
    /// 처음 수신된 카트(캐시 없음)는 true 반환 — 진입 이벤트로 처리.
    pub fn has_state_changed(&self, cart_id: i32, new_state: i32) -> bool {
        match self.entries.get(&cart_id) {
            Some(cached) => cached.state != new_state,
            None => true,
        }
    }

    /// 캐시에 저장된 last_processed_node_id와 새 값이 다른지 확인.
    /// 달라졌다 = 카트가 다음 노드를 완료했다는 의미.
    /// 처음 수신된 카트(캐시 없음)는 true 반환 — 진입 이벤트로 처리.
    pub fn has_node_changed(&self, cart_id: i32, new_node_id: &str) -> bool {
        match self.entries.get(&cart_id) {
            Some(cached) => cached.last_processed_node_id != new_node_id,
            None => true,
        }
    }

    /// 캐시에 저장된 last_action_result와 새 값이 다른지 확인.
    /// 처음 수신된 카트(캐시 없음)이면서 result != 0(UNKNOWN)이면 true.
    pub fn has_action_result_changed(&self, cart_id: i32, new_result: i32) -> bool {
        match self.entries.get(&cart_id) {
            Some(cached) => cached.last_action_result != new_result,
            None => new_result != 0,
        }
    }

    /// cart_id로 캐시된 상태 조회
    pub fn get(&self, cart_id: i32) -> Option<&CachedCartState> {
        self.entries.get(&cart_id)
    }

    /// IDLE + 배터리 충분 + 미션 없는 카트 중 배터리 최고인 1대 반환.
    /// 동일 배터리면 cart_id가 작은 카트 우선.
    pub fn find_dispatchable_cart(&self, min_battery: f32) -> Option<i32> {
        use crate::proto::fms_v1::CartState;
        for (id, c) in &self.entries {
            eprintln!("[dispatch_check] cart={} state={} (idle={}) battery={:.1} mission='{}'",
                id, c.state, CartState::Idle as i32, c.battery_level, c.current_mission_id);
        }
        self.entries.iter()
            .filter(|(_, c)| {
                c.state == CartState::Idle as i32
                    && c.battery_level >= min_battery
                    && c.current_mission_id.is_empty()
            })
            .max_by(|(id_a, a), (id_b, b)| {
                a.battery_level.partial_cmp(&b.battery_level)
                    .unwrap_or(std::cmp::Ordering::Equal)
                    .then_with(|| id_b.cmp(id_a)) // 동일 배터리 → 작은 id 우선
            })
            .map(|(id, _)| *id)
    }

    /// IDLE 상태인 카트의 cart_id 목록 반환.
    /// 충전 완료(100%) 시 ROS/Unity가 IDLE로 전환한다는 약속을 전제로 함.
    /// 미션 배정 진입점(주문 수신 / 미션 완료 / 충전 완료)에서 공통으로 호출됨.
    pub fn get_idle_carts(&self) -> Vec<i32> {
        use crate::proto::fms_v1::CartState;
        self.entries
            .iter()
            .filter(|(_, cached)| cached.state == CartState::Idle as i32)
            .map(|(cart_id, _)| *cart_id)
            .collect()
    }
}
