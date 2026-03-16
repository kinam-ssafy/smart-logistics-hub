use sqlx::PgPool;
use crate::proto::fms_v1::CartStatus;
use crate::state::FleetState;

// TODO: 카트 상태 전환 이벤트 처리
//  - CartStateCache.has_state_changed() 로 전환 감지
//  - ERROR 상태 진입 → 알림 생성
//  - 상태 전환 시 cart_status_log INSERT (event_type = 'STATE_CHANGE')

pub async fn handle_state_change(_pool: &PgPool, _fleet: &FleetState, _status: &CartStatus) {
    // 구현 예정
}
