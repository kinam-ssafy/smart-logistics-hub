use std::collections::{HashMap, HashSet};

/// 경로 상의 한 지점: (노드 ID, 도착 타임스텝)
pub type TimedNode = (usize, u32);

/// 시간-공간 예약 테이블
/// A* 탐색 중 충돌 검사, 경로 확정 후 예약 등록에 사용
pub struct ReservationTable {
    /// (node_id, timestep) → cart_id
    entries: HashMap<(usize, u32), i32>,
    /// cart_id → 해당 카트가 점유한 (node_id, timestep) 집합
    by_cart: HashMap<i32, HashSet<(usize, u32)>>,
}

impl ReservationTable {
    pub fn new() -> Self {
        Self {
            entries: HashMap::new(),
            by_cart: HashMap::new(),
        }
    }

    /// 특정 (node, timestep)이 사용 가능한지 확인 (A* 탐색 중 호출)
    pub fn is_available(&self, node_id: usize, timestep: u32) -> bool {
        !self.entries.contains_key(&(node_id, timestep))
    }

    /// 특정 (node, timestep)을 점유 중인 cart_id 반환
    pub fn occupant(&self, node_id: usize, timestep: u32) -> Option<i32> {
        self.entries.get(&(node_id, timestep)).copied()
    }

    /// 경로 확정 후 전체 경로를 예약 등록
    /// path: [(node_id, timestep), ...] — A*가 반환한 시간 경로
    pub fn reserve(&mut self, cart_id: i32, path: &[TimedNode]) {
        let cart_set = self.by_cart.entry(cart_id).or_default();
        for &(node_id, t) in path {
            self.entries.insert((node_id, t), cart_id);
            cart_set.insert((node_id, t));
        }
    }

    /// 미션 완료/취소 시 해당 카트의 모든 예약 해제
    pub fn release(&mut self, cart_id: i32) {
        if let Some(keys) = self.by_cart.remove(&cart_id) {
            for key in &keys {
                self.entries.remove(key);
            }
        }
    }

    /// 현재 시각 이전의 과거 타임스텝 엔트리 정리
    /// 메모리 누수 방지용, 주기적으로 호출
    pub fn cleanup(&mut self, current_time: u32) {
        // entries에서 과거 제거
        self.entries.retain(|&(_, t), _| t >= current_time);
        // by_cart에서도 과거 제거
        for keys in self.by_cart.values_mut() {
            keys.retain(|&(_, t)| t >= current_time);
        }
        // 빈 카트 엔트리 제거
        self.by_cart.retain(|_, keys| !keys.is_empty());
    }

    /// 현재 예약 수 (디버그/모니터링용)
    pub fn len(&self) -> usize {
        self.entries.len()
    }

    pub fn is_empty(&self) -> bool {
        self.entries.is_empty()
    }
}
