use crate::proto::fms_v1::CartStatus;
use crate::state::{FmsState, CartEventLog, EventType};

/// 카트 상태 전환 감지 → 이벤트 버퍼에 push (DB 기록은 세션 종료 시 일괄)
pub async fn handle_state_change(fms: &FmsState, status: &CartStatus) {
    // 이전 캐시와 상태가 같으면 처리 안 함 (10Hz 중복 방지)
    if !fms.carts.read().await.has_state_changed(status.cart_id, status.state) {
        return;
    }

    fms.push_event(CartEventLog::from_status(status, EventType::StateChange)).await;
}
