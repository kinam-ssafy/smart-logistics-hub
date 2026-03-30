use axum::{extract::State, http::StatusCode, response::IntoResponse, Json};

use crate::web::state::AppState;
use super::types::InventoryRow;

/// GET /api/dashboard/inventory — 카테고리별 재고 현황 집계
pub async fn get_inventory(State(state): State<AppState>) -> impl IntoResponse {
    let result = sqlx::query_as::<_, InventoryRow>(
        "SELECT
            c.category_code,
            c.name_ko                                          AS category_name,
            COUNT(t.tote_id)                                   AS total_totes,
            COUNT(*) FILTER (WHERE t.status = 'ON_SHELF')      AS on_shelf,
            COUNT(*) FILTER (WHERE t.status = 'IN_TRANSIT')    AS in_transit,
            COUNT(*) FILTER (WHERE t.status = 'EMPTY')         AS empty,
            COALESCE(SUM(t.quantity), 0)                       AS total_quantity
         FROM categories c
         JOIN items      i ON i.category_code = c.category_code
         JOIN shelves    s ON s.item_id        = i.item_id
         JOIN totes      t ON t.shelf_id       = s.shelf_id
         GROUP BY c.category_code, c.name_ko
         ORDER BY c.category_code",
    )
    .fetch_all(&state.pool)
    .await;

    match result {
        Ok(rows) => Json(rows).into_response(),
        Err(e) => {
            eprintln!("get_inventory 쿼리 실패: {e}");
            StatusCode::INTERNAL_SERVER_ERROR.into_response()
        }
    }
}
