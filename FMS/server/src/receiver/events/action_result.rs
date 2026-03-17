use crate::proto::fms_v1::{CartStatus, ActionResult};
use crate::state::{FmsState, CartEventLog, EventType};

/// 액션 결과 감지 → 실패 시에만 이벤트 버퍼에 push
/// SUCCESS나 UNKNOWN은 기록하지 않음 (정상 흐름)
pub async fn handle_action_result(fms: &FmsState, status: &CartStatus) {
    let result = status.last_action_result;

    // SUCCESS, UNKNOWN → 기록 불필요
    if result == ActionResult::ResultSuccess as i32
        || result == ActionResult::ResultUnknown as i32
    {
        return;
    }

    // 이전과 동일한 결과면 중복 push 방지
    if !fms.carts.read().await.has_action_result_changed(status.cart_id, result) {
        return;
    }

    fms.push_event(CartEventLog::from_status(status, EventType::ActionResult)).await;
}
