use sqlx::PgPool;
use crate::proto::fms_v1::CartStatus;
use crate::state::FleetState;

// TODO: 미션 완료 처리
//  - ActiveMissionMap.get_by_cart() → 현재 노드가 마지막(CHARGE)인지 확인
//  - missions.status = 'COMPLETED', completed_at = NOW()
//  - carts.current_mission_id = NULL
//  - cart_status_log INSERT (event_type = 'MISSION_COMPLETE')
//  - ActiveMissionMap.complete() → 메모리에서 제거

pub async fn handle_mission_done(_pool: &PgPool, _fleet: &FleetState, _status: &CartStatus) {
    // 구현 예정
}
