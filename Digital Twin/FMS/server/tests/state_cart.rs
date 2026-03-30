use fms_sever::state::CartStateCache;
use fms_sever::proto::fms_v1::CartStatus;

// CART_STATE_IDLE=1, CART_STATE_MOVING=2, CART_STATE_ERROR=6
fn make_status(cart_id: i32, state: i32, node_id: &str, result: i32) -> CartStatus {
    CartStatus {
        cart_id,
        x: 1.0,
        y: 2.0,
        yaw: 0.5,
        state,
        battery_level: 80.0,
        current_mission_id: "M-001".into(),
        last_processed_node_id: node_id.into(),
        last_action_result: result,
        timestamp: None,
    }
}

// ─────────────────────────────────────────────
// update
// ─────────────────────────────────────────────

/// 처음 보는 cart_id를 수신하면 캐시에 새 엔트리가 생성된다.
#[test]
fn test_update_inserts_new_cart() {
    let mut cache = CartStateCache::new();
    assert!(cache.entries.get(&1).is_none());

    cache.update(&make_status(1, 0, "", 0));

    let entry = cache.entries.get(&1).unwrap();
    assert_eq!(entry.x, 1.0);
    assert_eq!(entry.y, 2.0);
    assert_eq!(entry.state, 0);
    assert_eq!(entry.battery_level, 80.0);
}

/// 같은 cart_id로 다시 수신하면 기존 엔트리를 최신 값으로 덮어쓴다.
#[test]
fn test_update_overwrites_existing_cart() {
    let mut cache = CartStateCache::new();
    cache.update(&make_status(1, 0, "N-001", 0));

    let mut second = make_status(1, 1, "N-002", 1);
    second.x = 5.0;
    second.battery_level = 60.0;
    cache.update(&second);

    let entry = cache.entries.get(&1).unwrap();
    assert_eq!(entry.state, 1);
    assert_eq!(entry.x, 5.0);
    assert_eq!(entry.battery_level, 60.0);
    assert_eq!(entry.last_processed_node_id, "N-002");
}

/// 여러 카트의 상태가 서로 독립적으로 저장된다.
#[test]
fn test_update_multiple_carts_independent() {
    let mut cache = CartStateCache::new();
    cache.update(&make_status(1, 0, "N-A", 0));
    cache.update(&make_status(2, 1, "N-B", 0));
    cache.update(&make_status(3, 2, "N-C", 0));

    assert_eq!(cache.entries.len(), 3);
    assert_eq!(cache.entries.get(&1).unwrap().state, 0);
    assert_eq!(cache.entries.get(&2).unwrap().state, 1);
    assert_eq!(cache.entries.get(&3).unwrap().state, 2);
}

/// update 시 last_seen_at이 현재 시각으로 기록된다.
#[test]
fn test_update_sets_last_seen_at() {
    let mut cache = CartStateCache::new();
    let before = std::time::Instant::now();
    cache.update(&make_status(1, 0, "", 0));

    let entry = cache.entries.get(&1).unwrap();
    assert!(entry.last_seen_at >= before);
}

// ─────────────────────────────────────────────
// has_state_changed
// ─────────────────────────────────────────────

/// 캐시에 없는 카트는 처음 진입 이벤트이므로 true를 반환한다.
#[test]
fn test_has_state_changed_unknown_cart_returns_true() {
    let cache = CartStateCache::new();
    assert!(cache.has_state_changed(99, 1));
}

/// 캐시에 저장된 상태와 동일한 값이 오면 변화 없음(false).
#[test]
fn test_has_state_changed_same_state_returns_false() {
    let mut cache = CartStateCache::new();
    cache.update(&make_status(1, 1, "", 0));

    assert!(!cache.has_state_changed(1, 1));
}

/// 캐시와 다른 상태가 오면 전환 감지(true).
#[test]
fn test_has_state_changed_different_state_returns_true() {
    let mut cache = CartStateCache::new();
    cache.update(&make_status(1, 1 /*IDLE*/, "", 0));

    assert!(cache.has_state_changed(1, 2 /*MOVING*/));
}

/// has_state_changed는 조회만 하고 캐시를 변경하지 않는다.
#[test]
fn test_has_state_changed_does_not_mutate_cache() {
    let mut cache = CartStateCache::new();
    cache.update(&make_status(1, 1, "", 0));

    cache.has_state_changed(1, 2);

    assert_eq!(cache.entries.get(&1).unwrap().state, 1);
}

// ─────────────────────────────────────────────
// has_node_changed
// ─────────────────────────────────────────────

/// 캐시에 없는 카트는 처음 진입 이벤트이므로 true를 반환한다.
#[test]
fn test_has_node_changed_unknown_cart_returns_true() {
    let cache = CartStateCache::new();
    assert!(cache.has_node_changed(99, "N-001"));
}

/// 캐시에 저장된 node_id와 동일한 값이 오면 변화 없음(false).
#[test]
fn test_has_node_changed_same_node_returns_false() {
    let mut cache = CartStateCache::new();
    cache.update(&make_status(1, 2, "N-001", 0));

    assert!(!cache.has_node_changed(1, "N-001"));
}

/// 새로운 node_id가 오면 노드 완료로 감지(true).
#[test]
fn test_has_node_changed_different_node_returns_true() {
    let mut cache = CartStateCache::new();
    cache.update(&make_status(1, 2, "N-001", 0));

    assert!(cache.has_node_changed(1, "N-002"));
}

/// node_id가 빈 문자열에서 실제 값으로 바뀌는 것도 변화로 감지한다.
/// (미션 시작 직후 첫 노드 완료 시나리오)
#[test]
fn test_has_node_changed_from_empty_to_node() {
    let mut cache = CartStateCache::new();
    cache.update(&make_status(1, 2, "", 0)); // 아직 완료한 노드 없음

    assert!(cache.has_node_changed(1, "N-001")); // 첫 노드 완료
}

/// has_node_changed는 조회만 하고 캐시를 변경하지 않는다.
#[test]
fn test_has_node_changed_does_not_mutate_cache() {
    let mut cache = CartStateCache::new();
    cache.update(&make_status(1, 2, "N-001", 0));

    cache.has_node_changed(1, "N-002");

    assert_eq!(cache.entries.get(&1).unwrap().last_processed_node_id, "N-001");
}

// ─────────────────────────────────────────────
// get_idle_carts
// ─────────────────────────────────────────────

/// 캐시가 비어있으면 빈 목록을 반환한다.
#[test]
fn test_get_idle_carts_empty_cache() {
    let cache = CartStateCache::new();
    assert!(cache.get_idle_carts().is_empty());
}

/// IDLE 상태(=1)인 카트만 반환한다.
#[test]
fn test_get_idle_carts_returns_only_idle() {
    let mut cache = CartStateCache::new();
    cache.update(&make_status(1, 1 /*IDLE*/,    "", 0));
    cache.update(&make_status(2, 2 /*MOVING*/,  "", 0));
    cache.update(&make_status(3, 5 /*CHARGING*/,"", 0));
    cache.update(&make_status(4, 1 /*IDLE*/,    "", 0));

    let idle = cache.get_idle_carts();
    assert_eq!(idle.len(), 2);
    assert!(idle.contains(&1));
    assert!(idle.contains(&4));
}

/// 모든 카트가 IDLE이 아니면 빈 목록을 반환한다.
#[test]
fn test_get_idle_carts_none_idle() {
    let mut cache = CartStateCache::new();
    cache.update(&make_status(1, 2 /*MOVING*/,  "", 0));
    cache.update(&make_status(2, 5 /*CHARGING*/,"", 0));
    cache.update(&make_status(3, 6 /*ERROR*/,   "", 0));

    assert!(cache.get_idle_carts().is_empty());
}

/// 충전 완료 후 IDLE로 전환된 카트가 목록에 포함된다.
/// (ROS/Unity가 충전 100% 시 IDLE로 전환하는 약속을 반영)
#[test]
fn test_get_idle_carts_after_charging_complete() {
    let mut cache = CartStateCache::new();
    cache.update(&make_status(1, 5 /*CHARGING*/, "", 0));

    // 충전 완료 → IDLE 전환
    cache.update(&make_status(1, 1 /*IDLE*/, "", 0));

    let idle = cache.get_idle_carts();
    assert_eq!(idle.len(), 1);
    assert!(idle.contains(&1));
}
