use sqlx::PgPool;
use crate::proto::fms_v1::CartStatus;

// TODO: PICKUP_FAILED, PATH_BLOCKED 이벤트 처리
//  - PICKUP_FAILED → 알림 생성 + 휴먼 에러 처리 미션 판단
//  - PATH_BLOCKED  → 알림 생성

pub async fn handle_action_result(_pool: &PgPool, _status: &CartStatus) {
    // 구현 예정
}
