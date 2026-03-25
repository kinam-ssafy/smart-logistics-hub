use axum::{extract::State, http::StatusCode, response::IntoResponse, Json};

use crate::web::state::AppState;
use super::types::{OrderSummary, OrderItem};

/// GET /api/dashboard/orders — 현재 세션 주문 상태별 집계 + 최근 주문 목록
pub async fn get_orders(State(state): State<AppState>) -> impl IntoResponse {
    #[derive(sqlx::FromRow)]
    struct SummaryRow {
        pending: i64,
        processing: i64,
        fulfilled: i64,
        cancelled: i64,
        avg_wait_time_sec: Option<f64>,
        avg_fulfillment_time_sec: Option<f64>,
    }

    #[derive(sqlx::FromRow)]
    struct RecentOrderRow {
        order_id: i32,
        status: String,
        item_count: i64,
        created_at: String,
    }

    let summary = sqlx::query_as::<_, SummaryRow>(
        "SELECT \
            COUNT(*) FILTER (WHERE status = 'PENDING')    AS pending, \
            COUNT(*) FILTER (WHERE status = 'PROCESSING') AS processing, \
            COUNT(*) FILTER (WHERE status = 'FULFILLED')  AS fulfilled, \
            COUNT(*) FILTER (WHERE status = 'CANCELLED')  AS cancelled, \
            (AVG(EXTRACT(EPOCH FROM (assigned_at - created_at))) \
                FILTER (WHERE assigned_at IS NOT NULL))::FLOAT8 \
                AS avg_wait_time_sec, \
            (AVG(EXTRACT(EPOCH FROM (fulfilled_at - created_at))) \
                FILTER (WHERE fulfilled_at IS NOT NULL))::FLOAT8 \
                AS avg_fulfillment_time_sec \
         FROM orders \
         WHERE session_id = (SELECT MAX(session_id) FROM simulation_sessions)",
    )
    .fetch_one(&state.pool)
    .await;

    let recent = sqlx::query_as::<_, RecentOrderRow>(
        "SELECT o.order_id, o.status, \
                COUNT(ol.line_id) AS item_count, \
                TO_CHAR(o.created_at, 'YYYY-MM-DD\"T\"HH24:MI:SS\"Z\"') AS created_at \
         FROM orders o \
         LEFT JOIN order_lines ol ON o.order_id = ol.order_id \
         WHERE o.session_id = (SELECT MAX(session_id) FROM simulation_sessions) \
         GROUP BY o.order_id, o.status, o.created_at \
         ORDER BY o.created_at DESC \
         LIMIT 20",
    )
    .fetch_all(&state.pool)
    .await;

    match (summary, recent) {
        (Ok(s), Ok(orders_rows)) => {
            let total = s.pending + s.processing + s.fulfilled + s.cancelled;
            let fulfillment_rate = if total > 0 {
                (s.fulfilled as f64 / total as f64 * 1000.0).round() / 1000.0
            } else {
                0.0
            };

            let orders: Vec<OrderItem> = orders_rows
                .into_iter()
                .map(|r| OrderItem {
                    order_id: r.order_id,
                    status: r.status,
                    item_count: r.item_count,
                    created_at: r.created_at,
                })
                .collect();

            Json(OrderSummary {
                pending: s.pending,
                processing: s.processing,
                fulfilled: s.fulfilled,
                cancelled: s.cancelled,
                total,
                fulfillment_rate,
                avg_wait_time_sec: (s.avg_wait_time_sec.unwrap_or(0.0) * 10.0).round() / 10.0,
                avg_fulfillment_time_sec: (s.avg_fulfillment_time_sec.unwrap_or(0.0) * 10.0).round() / 10.0,
                orders,
            })
            .into_response()
        }
        (Err(e), _) | (_, Err(e)) => {
            eprintln!("get_orders 쿼리 실패: {e}");
            StatusCode::INTERNAL_SERVER_ERROR.into_response()
        }
    }
}
