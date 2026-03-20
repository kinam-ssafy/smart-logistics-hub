use fms_sever::state::{ActiveMissionMap, ActiveMission, ActiveNode};

fn make_mission(mission_id: &str, cart_id: i32, node_count: usize) -> ActiveMission {
    ActiveMission {
        mission_id: mission_id.into(),
        cart_id,
        order_id: Some(1),
        nodes: (0..node_count)
            .map(|i| ActiveNode {
                node_id: format!("N-{:03}", i),
                target_x: i as f32,
                target_y: 0.0,
                action: 0,
                target_item: None,
                target_quantity: 0,
                target_floor: 0,
            })
            .collect(),
        current_node_index: 0,
    }
}

// ─────────────────────────────────────────────
// register / get_by_cart
// ─────────────────────────────────────────────

/// 미션을 등록하면 mission_id와 cart_id 양쪽으로 조회할 수 있다.
#[test]
fn test_register_and_get_by_cart() {
    let mut map = ActiveMissionMap::new();
    map.register(make_mission("M-001", 1, 3));

    let m = map.get_by_cart(1).unwrap();
    assert_eq!(m.mission_id, "M-001");
    assert_eq!(m.cart_id, 1);
    assert_eq!(m.nodes.len(), 3);
}

/// 등록되지 않은 카트는 None을 반환한다.
#[test]
fn test_get_by_cart_unknown_returns_none() {
    let map = ActiveMissionMap::new();
    assert!(map.get_by_cart(99).is_none());
}

/// 여러 카트의 미션이 서로 독립적으로 저장된다.
#[test]
fn test_register_multiple_carts_independent() {
    let mut map = ActiveMissionMap::new();
    map.register(make_mission("M-001", 1, 2));
    map.register(make_mission("M-002", 2, 4));

    assert_eq!(map.get_by_cart(1).unwrap().mission_id, "M-001");
    assert_eq!(map.get_by_cart(2).unwrap().mission_id, "M-002");
    assert_eq!(map.by_mission.len(), 2);
    assert_eq!(map.by_cart.len(), 2);
}

// ─────────────────────────────────────────────
// advance_node
// ─────────────────────────────────────────────

/// 다음 노드로 진행하면 current_node_index가 1 증가하고 true를 반환한다.
#[test]
fn test_advance_node_increments_index() {
    let mut map = ActiveMissionMap::new();
    map.register(make_mission("M-001", 1, 3)); // 노드 0,1,2

    let advanced = map.advance_node("M-001");

    assert!(advanced);
    assert_eq!(map.get_by_cart(1).unwrap().current_node_index, 1);
}

/// 마지막 노드에서 advance_node는 false를 반환하고 인덱스를 초과하지 않는다.
#[test]
fn test_advance_node_stops_at_last() {
    let mut map = ActiveMissionMap::new();
    map.register(make_mission("M-001", 1, 2)); // 노드 0,1

    map.advance_node("M-001"); // 0 → 1
    let at_last = map.advance_node("M-001"); // 1 → 2 (초과, false)

    assert!(!at_last);
    assert_eq!(map.get_by_cart(1).unwrap().current_node_index, 1);
}

/// 존재하지 않는 mission_id에 advance_node를 호출하면 false를 반환한다.
#[test]
fn test_advance_node_unknown_mission_returns_false() {
    let mut map = ActiveMissionMap::new();
    assert!(!map.advance_node("M-UNKNOWN"));
}

// ─────────────────────────────────────────────
// complete
// ─────────────────────────────────────────────

/// 미션 완료 시 by_mission과 by_cart에서 모두 제거된다.
#[test]
fn test_complete_removes_from_both_maps() {
    let mut map = ActiveMissionMap::new();
    map.register(make_mission("M-001", 1, 2));

    let removed = map.complete("M-001");

    assert!(removed.is_some());
    assert_eq!(removed.unwrap().mission_id, "M-001");
    assert!(map.by_mission.is_empty());
    assert!(map.by_cart.is_empty());
}

/// 존재하지 않는 mission_id를 complete하면 None을 반환한다.
#[test]
fn test_complete_unknown_returns_none() {
    let mut map = ActiveMissionMap::new();
    assert!(map.complete("M-UNKNOWN").is_none());
}

/// complete 후 해당 카트에 새 미션을 등록할 수 있다.
#[test]
fn test_complete_then_register_new_mission() {
    let mut map = ActiveMissionMap::new();
    map.register(make_mission("M-001", 1, 2));
    map.complete("M-001");

    map.register(make_mission("M-002", 1, 3));
    assert_eq!(map.get_by_cart(1).unwrap().mission_id, "M-002");
}

// ─────────────────────────────────────────────
// abort
// ─────────────────────────────────────────────

/// abort는 complete와 동일하게 by_mission과 by_cart에서 모두 제거한다.
#[test]
fn test_abort_same_as_complete() {
    let mut map = ActiveMissionMap::new();
    map.register(make_mission("M-001", 1, 2));

    let removed = map.abort("M-001");

    assert!(removed.is_some());
    assert!(map.by_mission.is_empty());
    assert!(map.by_cart.is_empty());
}

/// abort 후 동일 카트로 조회하면 None을 반환한다.
#[test]
fn test_abort_then_get_by_cart_returns_none() {
    let mut map = ActiveMissionMap::new();
    map.register(make_mission("M-001", 1, 2));
    map.abort("M-001");

    assert!(map.get_by_cart(1).is_none());
}
