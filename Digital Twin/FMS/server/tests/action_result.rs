use fms_sever::proto::fms_v1::{CartStatus, ActionResult};
use fms_sever::state::{FmsState, EventType};
use fms_sever::receiver::events::action_result::handle_action_result;

fn make_status(cart_id: i32, action_result: i32) -> CartStatus {
    CartStatus {
        cart_id,
        x: 1.0,
        y: 2.0,
        yaw: 0.0,
        state: 2, // MOVING
        battery_level: 80.0,
        current_mission_id: "M-001".into(),
        last_processed_node_id: "N-001".into(),
        last_action_result: action_result,
        timestamp: None,
    }
}

/// PICKUP_FAILED → 이벤트 버퍼에 1건 push
#[tokio::test]
async fn test_pickup_failed_pushes_event() {
    let fms = FmsState::new();
    let status = make_status(1, ActionResult::ResultPickupFailed as i32);

    handle_action_result(&fms, &status).await;

    let events = fms.drain_events().await;
    assert_eq!(events.len(), 1);
    assert_eq!(events[0].event_type, EventType::ActionResult);
    assert_eq!(events[0].last_action_result, "RESULT_PICKUP_FAILED");
}

/// PATH_BLOCKED → 이벤트 버퍼에 1건 push
#[tokio::test]
async fn test_path_blocked_pushes_event() {
    let fms = FmsState::new();
    let status = make_status(1, ActionResult::ResultPathBlocked as i32);

    handle_action_result(&fms, &status).await;

    let events = fms.drain_events().await;
    assert_eq!(events.len(), 1);
    assert_eq!(events[0].last_action_result, "RESULT_PATH_BLOCKED");
}

/// FAILED_GENERIC → 이벤트 버퍼에 1건 push
#[tokio::test]
async fn test_failed_generic_pushes_event() {
    let fms = FmsState::new();
    let status = make_status(1, ActionResult::ResultFailedGeneric as i32);

    handle_action_result(&fms, &status).await;

    let events = fms.drain_events().await;
    assert_eq!(events.len(), 1);
    assert_eq!(events[0].last_action_result, "RESULT_FAILED_GENERIC");
}

/// SUCCESS → 이벤트 push 안 함
#[tokio::test]
async fn test_success_result_no_push() {
    let fms = FmsState::new();
    let status = make_status(1, ActionResult::ResultSuccess as i32);

    handle_action_result(&fms, &status).await;

    let events = fms.drain_events().await;
    assert!(events.is_empty());
}

/// UNKNOWN(0) → 이벤트 push 안 함
#[tokio::test]
async fn test_unknown_result_no_push() {
    let fms = FmsState::new();
    let status = make_status(1, ActionResult::ResultUnknown as i32);

    handle_action_result(&fms, &status).await;

    let events = fms.drain_events().await;
    assert!(events.is_empty());
}

/// 동일 결과 반복 수신 시 중복 push 안 함
#[tokio::test]
async fn test_same_result_no_duplicate_push() {
    let fms = FmsState::new();

    // 첫 번째 PICKUP_FAILED → push
    let status = make_status(1, ActionResult::ResultPickupFailed as i32);
    handle_action_result(&fms, &status).await;

    // 캐시 업데이트 (handler 순서 재현)
    fms.carts.write().await.update(&status);

    // 같은 PICKUP_FAILED 다시 수신 → 중복 방지
    handle_action_result(&fms, &status).await;

    let events = fms.drain_events().await;
    assert_eq!(events.len(), 1);
}
