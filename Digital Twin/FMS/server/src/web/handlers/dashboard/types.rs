use serde::Serialize;

// ── 주문 현황 ──────────────────────────────────
#[derive(Serialize)]
pub struct OrderSummary {
    pub pending: i64,
    pub processing: i64,
    pub fulfilled: i64,
    pub cancelled: i64,
    pub total: i64,
    pub fulfillment_rate: f64,
    pub avg_wait_time_sec: f64,
    pub avg_fulfillment_time_sec: f64,
    pub orders: Vec<OrderItem>,
}

#[derive(Serialize)]
pub struct OrderItem {
    pub order_id: i32,
    pub status: String,
    pub item_count: i64,
    pub created_at: String,
}

// ── 미션 현황 ──────────────────────────────────
#[derive(Serialize)]
pub struct MissionSummary {
    pub pending: i64,
    pub in_progress: i64,
    pub completed: i64,
    pub failed: i64,
    pub aborted: i64,
    pub total: i64,
    pub success_rate: f64,
    pub avg_duration_sec: f64,
    pub pickup_failures: i64,
    pub path_blocked_events: i64,
    pub human_assist_pending: i64,
}

// ── 카트 현황 ──────────────────────────────────
#[derive(Serialize)]
pub struct CartItemResponse {
    pub cart_id: i32,
    pub state: String,
    pub battery_level: f64,
    pub current_mission_id: Option<String>,
    pub missions_completed: i64,
}

#[derive(Serialize)]
pub struct CartSummaryResponse {
    pub total: i64,
    pub idle: i64,
    pub moving: i64,
    pub working: i64,
    pub charging: i64,
    pub error: i64,
    pub avg_battery: f64,
}

#[derive(Serialize)]
pub struct CartsResponse {
    pub summary: CartSummaryResponse,
    pub carts: Vec<CartItemResponse>,
}

// ── 재고 현황 ──────────────────────────────────
#[derive(Serialize, sqlx::FromRow)]
pub struct InventoryRow {
    pub category_code: String,
    pub category_name: String,
    pub total_totes: i64,
    pub on_shelf: i64,
    pub in_transit: i64,
    pub empty: i64,
    pub total_quantity: i64,
}
