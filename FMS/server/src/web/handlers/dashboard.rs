use sqlx::PgPool;

// TODO: 대시보드 집계 핸들러
//  - GET /api/dashboard/orders    — 주문 현황 집계
//  - GET /api/dashboard/missions  — 미션 현황 집계
//  - GET /api/dashboard/carts     — 로봇 현황
//  - GET /api/dashboard/inventory — 재고 현황

pub async fn get_orders(_pool: &PgPool) {
    // 구현 예정
}

pub async fn get_missions(_pool: &PgPool) {
    // 구현 예정
}

pub async fn get_carts(_pool: &PgPool) {
    // 구현 예정
}

pub async fn get_inventory(_pool: &PgPool) {
    // 구현 예정
}
