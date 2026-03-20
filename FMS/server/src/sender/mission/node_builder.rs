use crate::proto::fms_v1::{MissionNode, ActionType};
use super::tote_query::PickTarget;
use super::zone_query::ZoneWaypoint;

pub fn build_pickup_node(target: &PickTarget, index: usize) -> MissionNode {
    MissionNode {
        node_id: format!("pick_{}", index),
        target_x: target.ros_x as f32,
        target_y: target.ros_y as f32,
        action: ActionType::ActionPickup as i32,
        target_item: target.barcode.clone(),
        target_quantity: 1,
        target_floor: target.floor_level,
    }
}

fn build_zone_node(node_id: &str, zone: &ZoneWaypoint, action: ActionType) -> MissionNode {
    MissionNode {
        node_id: node_id.into(),
        target_x: zone.ros_x as f32,
        target_y: zone.ros_y as f32,
        action: action as i32,
        target_item: String::new(),
        target_quantity: 0,
        target_floor: 0,
    }
}

pub fn build_dropoff_node(zone: &ZoneWaypoint) -> MissionNode {
    build_zone_node("dropoff", zone, ActionType::ActionDropoff)
}

pub fn build_charge_node(zone: &ZoneWaypoint) -> MissionNode {
    build_zone_node("charge", zone, ActionType::ActionCharge)
}
