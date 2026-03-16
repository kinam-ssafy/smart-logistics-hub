use sqlx::PgPool;
use crate::proto::fms_v1::CartStatus;

// TODO: 카트 상태 전환 이벤트 처리
//  - ERROR 상태 진입 → 알림 생성
//  - CHARGING 전환 감지

pub async fn handle_state_change(_pool: &PgPool, _status: &CartStatus) {
    // 구현 예정
}
