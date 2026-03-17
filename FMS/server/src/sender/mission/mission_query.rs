use sqlx::PgPool;
use crate::proto::fms_v1::MissionNode;
use crate::state::action_type_to_str;

/// missions + mission_nodes 트랜잭션 INSERT
/// 노드 INSERT 중 실패 시 전체 롤백
pub async fn insert_mission(
    pool: &PgPool,
    mission_id: &str,
    session_id: i32,
    cart_id: i32,
    order_id: i32,
    nodes: &[MissionNode],
) -> Result<(), sqlx::Error> {
    let mut tx = pool.begin().await?;

    sqlx::query(
        "INSERT INTO missions (mission_id, session_id, cart_id, order_id, command_type, status) \
         VALUES ($1, $2, $3, $4, 'CMD_MISSION', 'PENDING')"
    )
    .bind(mission_id)
    .bind(session_id)
    .bind(cart_id)
    .bind(order_id)
    .execute(&mut *tx)
    .await?;

    for (seq, node) in nodes.iter().enumerate() {
        sqlx::query(
            "INSERT INTO mission_nodes \
             (node_id, mission_id, sequence_order, target_x, target_y, \
              action, target_item, target_quantity, target_floor) \
             VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)"
        )
        .bind(&node.node_id)
        .bind(mission_id)
        .bind(seq as i32)
        .bind(node.target_x as f64)
        .bind(node.target_y as f64)
        .bind(action_type_to_str(node.action))
        .bind(&node.target_item)
        .bind(node.target_quantity)
        .bind(node.target_floor)
        .execute(&mut *tx)
        .await?;
    }

    tx.commit().await?;
    Ok(())
}
