use sqlx::PgPool;
use crate::proto::fms_v1::CartStatus;
use crate::state::FmsState;

// TODO: 미션 완료 처리
//  - ActiveMissionMap.get_by_cart() → 현재 노드가 마지막(CHARGE)인지 확인
//  - 이벤트 버퍼 push (MISSION_COMPLETE)
//  - ActiveMissionMap.complete() → 메모리에서 제거
//  - missions / carts DB UPDATE는 세션 종료 시? or 즉시?
//    → missions 상태 변경은 즉시 해야 주문 추적 가능 (세션 종료 시 X)

pub async fn handle_mission_done(_pool: &PgPool, _fms: &FmsState, _status: &CartStatus) {
    // 구현 예정
}
