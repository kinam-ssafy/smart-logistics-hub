use fms_sever::proto::fms_v1::{CartStatus, CartState};
use fms_sever::state::{FmsState, EventType};
use fms_sever::receiver::events::state_change::handle_state_change;

fn make_status(cart_id: i32, state: i32) -> CartStatus {
    CartStatus {
        cart_id,
        x: 1.0,
        y: 2.0,
        yaw: 0.0,
        state,
        battery_level: 80.0,
        current_mission_id: "M-001".into(),
        last_processed_node_id: "N-001".into(),
        last_action_result: 0,
        timestamp: None,
    }
}

/// 캐시에 이전 상태가 없는 카트 → 첫 수신 → 상태 전환으로 감지되어 이벤트 push
#[tokio::test]
async fn test_state_change_first_status_pushes_event() {
    let fms = FmsState::new();
    let status = make_status(1, CartState::Moving as i32);

    handle_state_change(&fms, &status).await;

    let events = fms.drain_events().await;
    assert_eq!(events.len(), 1);
    assert_eq!(events[0].cart_id, 1);
    assert_eq!(events[0].event_type, EventType::StateChange);
    assert_eq!(events[0].state, "CART_STATE_MOVING");
}

/// 이전 상태(IDLE) → 새 상태(MOVING) → 상태 전환 감지, 이벤트 1건 push
#[tokio::test]
async fn test_state_change_pushes_event() {
    let fms = FmsState::new();

    // 캐시에 IDLE 상태로 먼저 등록
    let idle_status = make_status(1, CartState::Idle as i32);
    fms.carts.write().await.update(&idle_status);

    // MOVING 상태 수신 → 전환 감지
    let moving_status = make_status(1, CartState::Moving as i32);
    handle_state_change(&fms, &moving_status).await;

    let events = fms.drain_events().await;
    assert_eq!(events.len(), 1);
    assert_eq!(events[0].state, "CART_STATE_MOVING");
}

/// 동일 상태 반복 수신 시 이벤트 push 안 함
#[tokio::test]
async fn test_same_state_no_push() {
    let fms = FmsState::new();

    // 캐시에 MOVING 상태로 등록
    let status = make_status(1, CartState::Moving as i32);
    fms.carts.write().await.update(&status);

    // 같은 MOVING 상태 다시 수신
    handle_state_change(&fms, &status).await;

    let events = fms.drain_events().await;
    assert!(events.is_empty());
}

/// 연속 상태 전환 시 이벤트 2건 push (IDLE→MOVING→ERROR)
#[tokio::test]
async fn test_consecutive_state_changes_push_multiple() {
    let fms = FmsState::new();

    // IDLE로 초기화
    let idle = make_status(1, CartState::Idle as i32);
    fms.carts.write().await.update(&idle);

    // IDLE → MOVING (handler 순서 재현: process → update)
    let moving = make_status(1, CartState::Moving as i32);
    handle_state_change(&fms, &moving).await;
    fms.carts.write().await.update(&moving);

    // MOVING → ERROR
    let error = make_status(1, CartState::Error as i32);
    handle_state_change(&fms, &error).await;

    let events = fms.drain_events().await;
    assert_eq!(events.len(), 2);
    assert_eq!(events[0].state, "CART_STATE_MOVING");
    assert_eq!(events[1].state, "CART_STATE_ERROR");
}
