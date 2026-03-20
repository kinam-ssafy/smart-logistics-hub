use std::time::Instant;
use crate::proto::fms_v1::CartStatus;

/// proto CartStatus를 서버 도메인 관점으로 변환한 캐시 엔트리.
/// last_seen_at 등 서버 사이드 필드를 추가로 관리.
pub struct CachedCartState {
    pub x: f32,
    pub y: f32,
    pub yaw: f32,
    pub state: i32,
    pub battery_level: f32,
    pub current_mission_id: String,
    pub last_processed_node_id: String,
    pub last_action_result: i32,
    pub last_seen_at: Instant, // 마지막 수신 시각 (연결 끊김 감지용)
}

impl From<&CartStatus> for CachedCartState {
    fn from(s: &CartStatus) -> Self {
        Self {
            x: s.x,
            y: s.y,
            yaw: s.yaw,
            state: s.state,
            battery_level: s.battery_level,
            current_mission_id: s.current_mission_id.clone(),
            last_processed_node_id: s.last_processed_node_id.clone(),
            last_action_result: s.last_action_result,
            last_seen_at: Instant::now(),
        }
    }
}
