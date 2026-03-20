use sqlx::PgPool;

/// 주문 라인 1건 (order_lines 테이블 → 피킹 대상)
#[derive(sqlx::FromRow)]
pub struct OrderLine {
    pub line_id: i32,
    pub item_id: i32,
    pub quantity: i32,
}

/// order_lines에서 PENDING 상태인 라인 조회
pub async fn fetch_order_lines(pool: &PgPool, order_id: i32) -> Vec<OrderLine> {
    sqlx::query_as::<_, OrderLine>(
        "SELECT line_id, item_id, quantity \
         FROM order_lines \
         WHERE order_id = $1 AND status = 'PENDING' \
         ORDER BY line_id"
    )
    .bind(order_id)
    .fetch_all(pool)
    .await
    .unwrap_or_default()
}
