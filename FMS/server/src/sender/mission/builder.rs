use sqlx::PgPool;
use crate::proto::fms_v1::{MissionCommand, CommandType};
use crate::state::FmsState;
use super::{order_query, tote_query, zone_query, mission_query, node_builder};

fn generate_mission_id(order_id: i32) -> String {
    let ts = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .unwrap_or_default()
        .as_millis();
    format!("MSN_{}_{}", order_id, ts)
}

pub async fn build_mission(
    pool: &PgPool,
    fms: &FmsState,
    cart_id: i32,
    order_id: i32,
) -> Option<MissionCommand> {
    let lines = order_query::fetch_order_lines(pool, order_id).await;
    if lines.is_empty() {
        return None;
    }

    let targets = tote_query::fetch_pick_targets(pool, &lines).await;
    if targets.is_empty() {
        return None;
    }

    let (dropoff, charge) = tokio::join!(
        zone_query::fetch_dropoff_zone(pool),
        zone_query::fetch_charge_zone(pool, cart_id),
    );
    let dropoff = dropoff?;
    let charge = charge?;

    // 노드 조립: PICKUP × N → DROPOFF → CHARGE
    let mission_id = generate_mission_id(order_id);
    let mut nodes = Vec::with_capacity(targets.len() + 2);

    for (i, target) in targets.iter().enumerate() {
        nodes.push(node_builder::build_pickup_node(target, i));
    }
    nodes.push(node_builder::build_dropoff_node(&dropoff));
    nodes.push(node_builder::build_charge_node(&charge));

    // DB INSERT (트랜잭션 — 실패 시 전체 롤백)
    let session_id = fms.session_id.load(std::sync::atomic::Ordering::Relaxed);
    if let Err(e) = mission_query::insert_mission(pool, &mission_id, session_id, cart_id, order_id, &nodes).await {
        eprintln!("미션 DB INSERT 실패 ({}): {}", mission_id, e);
        return None;
    }

    Some(MissionCommand {
        mission_id,
        nodes,
        cart_id,
        command_type: CommandType::CmdMission as i32,
    })
}
