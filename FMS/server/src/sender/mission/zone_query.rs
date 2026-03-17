use sqlx::PgPool;

/// map_zones 조회 결과 (DROPOFF / CHARGE 등)
#[derive(sqlx::FromRow)]
pub struct ZoneWaypoint {
    pub zone_id: i32,
    pub ros_x: f64,
    pub ros_y: f64,
}

/// DROPOFF 구역 좌표 조회 (첫 번째 매칭)
pub async fn fetch_dropoff_zone(pool: &PgPool) -> Option<ZoneWaypoint> {
    sqlx::query_as::<_, ZoneWaypoint>(
        "SELECT zone_id, ros_x, ros_y \
         FROM map_zones \
         WHERE zone_type = 'DROPOFF' \
         LIMIT 1"
    )
    .fetch_optional(pool)
    .await
    .ok()
    .flatten()
}

/// 카트의 홈 충전 구역 좌표 조회
/// carts.home_zone_id → map_zones (CHARGE)
pub async fn fetch_charge_zone(pool: &PgPool, cart_id: i32) -> Option<ZoneWaypoint> {
    sqlx::query_as::<_, ZoneWaypoint>(
        "SELECT mz.zone_id, mz.ros_x, mz.ros_y \
         FROM carts c \
         JOIN map_zones mz ON c.home_zone_id = mz.zone_id \
         WHERE c.cart_id = $1 \
           AND mz.zone_type = 'CHARGE'"
    )
    .bind(cart_id)
    .fetch_optional(pool)
    .await
    .ok()
    .flatten()
}
