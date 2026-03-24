use sqlx::PgPool;
use super::order_query::OrderLine;

/// 피킹 대상 Tote 1건 (totes + shelf_slot_waypoints 조인 결과)
#[derive(sqlx::FromRow)]
pub struct PickTarget {
    pub line_id: i32,
    pub item_name: String,
    pub tote_id: i32,
    pub barcode: String,
    pub floor_level: i32,
    pub ros_x: f64,
    pub ros_y: f64,
}

/// 주문 라인별 피킹 대상 Tote 선택
/// item_id → shelves → totes (quantity > 0, ON_SHELF) → shelf_slot_waypoints (ROS2 좌표)
/// 라인당 1 Tote, slot_index 기준 첫 번째 매칭
pub async fn fetch_pick_targets(pool: &PgPool, lines: &[OrderLine]) -> Vec<PickTarget> {
    let mut targets = Vec::with_capacity(lines.len());

    for line in lines {
        let row = sqlx::query_as::<_, PickTarget>(
            "SELECT $1::int AS line_id, \
                    i.name AS item_name, \
                    t.tote_id, t.barcode, t.floor_level, \
                    w.ros_x, w.ros_y \
             FROM totes t \
             JOIN shelves s ON t.shelf_id = s.shelf_id \
             JOIN items i ON s.item_id = i.item_id \
             JOIN shelf_slot_waypoints w ON t.shelf_id = w.shelf_id \
                                        AND t.slot_index = w.slot_index \
             WHERE s.item_id = $2 \
               AND t.quantity > 0 \
               AND t.status = 'ON_SHELF' \
               AND t.slot_index BETWEEN 2 AND 4 \
             ORDER BY t.slot_index, t.floor_level \
             LIMIT 1"
        )
        .bind(line.line_id)
        .bind(line.item_id)
        .fetch_optional(pool)
        .await
        .ok()
        .flatten();

        if let Some(target) = row {
            targets.push(target);
        }
    }

    targets
}
