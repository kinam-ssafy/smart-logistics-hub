use fms_sever::proto::fms_v1::ActionType;
use fms_sever::sender::mission::node_builder;
use fms_sever::sender::mission::tote_query::PickTarget;
use fms_sever::sender::mission::zone_query::ZoneWaypoint;

fn make_pick_target(line_id: i32, barcode: &str, floor: i32, x: f64, y: f64) -> PickTarget {
    PickTarget {
        line_id,
        tote_id: 100 + line_id,
        barcode: barcode.into(),
        floor_level: floor,
        ros_x: x,
        ros_y: y,
    }
}

fn make_zone(zone_id: i32, x: f64, y: f64) -> ZoneWaypoint {
    ZoneWaypoint { zone_id, ros_x: x, ros_y: y }
}

#[test]
fn test_pickup_node_fields() {
    let target = make_pick_target(1, "TOTE_A_001_F2_C3", 2, 10.5, 20.3);
    let node = node_builder::build_pickup_node(&target, 0);

    assert_eq!(node.node_id, "pick_0");
    assert_eq!(node.action, ActionType::ActionPickup as i32);
    assert_eq!(node.target_item, "TOTE_A_001_F2_C3");
    assert_eq!(node.target_floor, 2);
    assert_eq!(node.target_quantity, 1);
    assert!((node.target_x - 10.5).abs() < 0.01);
    assert!((node.target_y - 20.3).abs() < 0.01);
}

#[test]
fn test_pickup_node_index_increments() {
    let target = make_pick_target(1, "TOTE_B", 3, 0.0, 0.0);
    let node0 = node_builder::build_pickup_node(&target, 0);
    let node1 = node_builder::build_pickup_node(&target, 1);
    let node2 = node_builder::build_pickup_node(&target, 2);

    assert_eq!(node0.node_id, "pick_0");
    assert_eq!(node1.node_id, "pick_1");
    assert_eq!(node2.node_id, "pick_2");
}

#[test]
fn test_dropoff_node_fields() {
    let zone = make_zone(10, 30.0, 40.0);
    let node = node_builder::build_dropoff_node(&zone);

    assert_eq!(node.node_id, "dropoff");
    assert_eq!(node.action, ActionType::ActionDropoff as i32);
    assert!(node.target_item.is_empty());
    assert_eq!(node.target_quantity, 0);
    assert_eq!(node.target_floor, 0);
    assert!((node.target_x - 30.0).abs() < 0.01);
    assert!((node.target_y - 40.0).abs() < 0.01);
}

#[test]
fn test_charge_node_fields() {
    let zone = make_zone(20, 50.0, 60.0);
    let node = node_builder::build_charge_node(&zone);

    assert_eq!(node.node_id, "charge");
    assert_eq!(node.action, ActionType::ActionCharge as i32);
    assert!(node.target_item.is_empty());
    assert!((node.target_x - 50.0).abs() < 0.01);
}

/// 미션 노드 전체 순서: PICKUP × 2 → DROPOFF → CHARGE
#[test]
fn test_full_node_sequence() {
    let targets = vec![
        make_pick_target(1, "TOTE_A", 1, 10.0, 20.0),
        make_pick_target(2, "TOTE_B", 3, 30.0, 40.0),
    ];
    let dropoff_zone = make_zone(10, 50.0, 60.0);
    let charge_zone = make_zone(20, 70.0, 80.0);

    let mut nodes = Vec::new();
    for (i, target) in targets.iter().enumerate() {
        nodes.push(node_builder::build_pickup_node(target, i));
    }
    nodes.push(node_builder::build_dropoff_node(&dropoff_zone));
    nodes.push(node_builder::build_charge_node(&charge_zone));

    assert_eq!(nodes.len(), 4);
    assert_eq!(nodes[0].action, ActionType::ActionPickup as i32);
    assert_eq!(nodes[1].action, ActionType::ActionPickup as i32);
    assert_eq!(nodes[2].action, ActionType::ActionDropoff as i32);
    assert_eq!(nodes[3].action, ActionType::ActionCharge as i32);

    // 순서 확인
    assert_eq!(nodes[0].target_item, "TOTE_A");
    assert_eq!(nodes[1].target_item, "TOTE_B");
}
