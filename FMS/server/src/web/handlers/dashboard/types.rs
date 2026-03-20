use serde::Serialize;

// ── 주문 현황 ──────────────────────────────────
#[derive(Serialize)]
pub struct OrderSummary {
    pub pending: i64,
    pub processing: i64,
    pub fulfilled: i64,
    pub cancelled: i64,
    pub total: i64,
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
}

// ── 카트 현황 ──────────────────────────────────
#[derive(Serialize, sqlx::FromRow)]
pub struct CartStatus {
    pub cart_id: i32,
    pub state: String,
    pub battery_level: f64,
    pub current_x: f64,
    pub current_y: f64,
    pub current_mission_id: Option<String>,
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
