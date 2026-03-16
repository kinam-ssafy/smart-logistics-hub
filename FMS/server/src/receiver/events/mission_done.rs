use sqlx::PgPool;
use crate::proto::fms_v1::CartStatus;

// TODO: 미션 완료 처리
//  - 미션 마지막 노드(CHARGE) 도착 → 미션 완료 DB 기록
//  - missions.status = 'COMPLETED', completed_at = NOW()
//  - carts.current_mission_id = NULL

pub async fn handle_mission_done(_pool: &PgPool, _status: &CartStatus) {
    // 구현 예정
}
