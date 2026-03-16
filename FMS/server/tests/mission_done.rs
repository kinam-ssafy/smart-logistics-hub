use fms_sever::proto::fms_v1::{CartStatus, ActionResult, ActionType};
use fms_sever::state::{FmsState, EventType, ActiveMission, ActiveNode};
use fms_sever::receiver::events::mission_done::handle_mission_done;

fn make_status(cart_id: i32, node_id: &str, result: i32) -> CartStatus {
    CartStatus {
        cart_id,
        x: 1.0,
        y: 2.0,
        yaw: 0.0,
        state: 2, // MOVING
        battery_level: 80.0,
        current_mission_id: "M-001".into(),
        last_processed_node_id: node_id.into(),
        last_action_result: result,
        timestamp: None,
    }
}

fn make_mission(cart_id: i32) -> ActiveMission {
    ActiveMission {
        mission_id: "M-001".into(),
        cart_id,
        order_id: Some(1),
        nodes: vec![
            ActiveNode {
                node_id: "node_pick".into(),
                target_x: 10.0,
                target_y: 20.0,
                action: ActionType::ActionPickup as i32,
                target_item: Some("TOTE_A_01".into()),
                target_quantity: 1,
                target_floor: 2,
            },
            ActiveNode {
                node_id: "node_dropoff".into(),
                target_x: 30.0,
                target_y: 40.0,
                action: ActionType::ActionDropoff as i32,
                target_item: None,
                target_quantity: 1,
                target_floor: 0,
            },
            ActiveNode {
                node_id: "node_charge".into(),
                target_x: 50.0,
                target_y: 60.0,
                action: ActionType::ActionCharge as i32,
                target_item: None,
                target_quantity: 0,
                target_floor: 0,
            },
        ],
        current_node_index: 0,
    }
}

fn lazy_pool() -> sqlx::PgPool {
    sqlx::postgres::PgPoolOptions::new()
        .connect_lazy("postgres://fms:***REDACTED***@localhost:5432/fms")
        .unwrap()
}

/// 마지막 노드 + SUCCESS → 이벤트 push + ActiveMissionMap에서 제거
#[tokio::test]
async fn test_last_node_success_completes_mission() {
    let fms = FmsState::new();
    let pool = lazy_pool();

    fms.missions.write().await.register(make_mission(1));

    let status = make_status(1, "node_charge", ActionResult::ResultSuccess as i32);
    handle_mission_done(&pool, &fms, &status).await;

    // 이벤트 버퍼에 MissionComplete 1건
    let events = fms.drain_events().await;
    assert_eq!(events.len(), 1);
    assert_eq!(events[0].event_type, EventType::MissionComplete);
    assert_eq!(events[0].current_mission_id, "M-001");

    // ActiveMissionMap에서 제거됨
    let missions = fms.missions.read().await;
    assert!(missions.get_by_cart(1).is_none());
    assert!(missions.by_mission.get("M-001").is_none());
}

/// 마지막 노드가 아닌 중간 노드 SUCCESS → 미션 완료 아님
#[tokio::test]
async fn test_middle_node_success_no_completion() {
    let fms = FmsState::new();
    let pool = lazy_pool();

    fms.missions.write().await.register(make_mission(1));

    let status = make_status(1, "node_pick", ActionResult::ResultSuccess as i32);
    handle_mission_done(&pool, &fms, &status).await;

    let events = fms.drain_events().await;
    assert!(events.is_empty());

    // 미션 여전히 활성
    assert!(fms.missions.read().await.get_by_cart(1).is_some());
}

/// 마지막 노드이지만 FAILED → 미션 완료 아님
#[tokio::test]
async fn test_last_node_failed_no_completion() {
    let fms = FmsState::new();
    let pool = lazy_pool();

    fms.missions.write().await.register(make_mission(1));

    let status = make_status(1, "node_charge", ActionResult::ResultFailedGeneric as i32);
    handle_mission_done(&pool, &fms, &status).await;

    let events = fms.drain_events().await;
    assert!(events.is_empty());

    assert!(fms.missions.read().await.get_by_cart(1).is_some());
}

/// 활성 미션이 없는 카트 → 무시
#[tokio::test]
async fn test_no_active_mission_ignored() {
    let fms = FmsState::new();
    let pool = lazy_pool();

    let status = make_status(99, "node_charge", ActionResult::ResultSuccess as i32);
    handle_mission_done(&pool, &fms, &status).await;

    let events = fms.drain_events().await;
    assert!(events.is_empty());
}

/// RESULT_UNKNOWN → 무시
#[tokio::test]
async fn test_unknown_result_ignored() {
    let fms = FmsState::new();
    let pool = lazy_pool();

    fms.missions.write().await.register(make_mission(1));

    let status = make_status(1, "node_charge", ActionResult::ResultUnknown as i32);
    handle_mission_done(&pool, &fms, &status).await;

    let events = fms.drain_events().await;
    assert!(events.is_empty());
}

/// 빈 node_id → 무시
#[tokio::test]
async fn test_empty_node_id_ignored() {
    let fms = FmsState::new();
    let pool = lazy_pool();

    fms.missions.write().await.register(make_mission(1));

    let status = make_status(1, "", ActionResult::ResultSuccess as i32);
    handle_mission_done(&pool, &fms, &status).await;

    let events = fms.drain_events().await;
    assert!(events.is_empty());
}
