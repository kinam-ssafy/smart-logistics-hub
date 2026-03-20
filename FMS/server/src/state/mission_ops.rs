use super::mission::{ActiveMissionMap, ActiveMission};

// TODO: ActiveMissionMap 조작 메서드

impl ActiveMissionMap {
    /// 미션 등록 — 카트에 미션 배정
    pub fn register(&mut self, mission: ActiveMission) {
        let cart_id = mission.cart_id;
        let mission_id = mission.mission_id.clone();
        self.by_mission.insert(mission_id.clone(), mission);
        self.by_cart.insert(cart_id, mission_id);
    }

    /// 카트 ID로 활성 미션 조회
    pub fn get_by_cart(&self, cart_id: i32) -> Option<&ActiveMission> {
        let mission_id = self.by_cart.get(&cart_id)?;
        self.by_mission.get(mission_id)
    }

    /// 다음 노드로 진행
    pub fn advance_node(&mut self, mission_id: &str) -> bool {
        if let Some(m) = self.by_mission.get_mut(mission_id) {
            if m.current_node_index + 1 < m.nodes.len() {
                m.current_node_index += 1;
                return true;
            }
        }
        false
    }

    /// 미션 완료 — 맵에서 제거
    pub fn complete(&mut self, mission_id: &str) -> Option<ActiveMission> {
        if let Some(m) = self.by_mission.remove(mission_id) {
            self.by_cart.remove(&m.cart_id);
            Some(m)
        } else {
            None
        }
    }

    /// 미션 중단 — 맵에서 제거
    pub fn abort(&mut self, mission_id: &str) -> Option<ActiveMission> {
        self.complete(mission_id)
    }
}
