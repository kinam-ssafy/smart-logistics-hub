use sqlx::PgPool;

use super::types::{OrderStats, MissionStats, SessionRow};

pub async fn fetch_session(pool: &PgPool, session_id: i32) -> Result<Option<SessionRow>, sqlx::Error> {
    sqlx::query_as::<_, SessionRow>(
        "SELECT session_id, name, description, params, result_summary, status, started_at, finished_at
         FROM simulation_sessions WHERE session_id = $1",
    )
    .bind(session_id)
    .fetch_optional(pool)
    .await
}

#[derive(sqlx::FromRow)]
struct OrderStatsRow {
    total: i64,
    fulfilled: i64,
    cancelled: i64,
    avg_fulfillment_secs: Option<f64>,
}

pub async fn fetch_order_stats(pool: &PgPool, session_id: i32) -> Result<OrderStats, sqlx::Error> {
    let row = sqlx::query_as::<_, OrderStatsRow>(
        "SELECT
            COUNT(*)                                                              AS total,
            COUNT(*) FILTER (WHERE status = 'FULFILLED')                         AS fulfilled,
            COUNT(*) FILTER (WHERE status = 'CANCELLED')                         AS cancelled,
            AVG(EXTRACT(EPOCH FROM (fulfilled_at - created_at)))
                FILTER (WHERE fulfilled_at IS NOT NULL)                          AS avg_fulfillment_secs
         FROM orders WHERE session_id = $1",
    )
    .bind(session_id)
    .fetch_one(pool)
    .await?;

    Ok(OrderStats {
        total: row.total,
        fulfilled: row.fulfilled,
        cancelled: row.cancelled,
        avg_fulfillment_secs: row.avg_fulfillment_secs,
    })
}

#[derive(sqlx::FromRow)]
struct MissionStatsRow {
    total: i64,
    completed: i64,
    failed: i64,
    avg_duration_secs: Option<f64>,
}

pub async fn fetch_mission_stats(pool: &PgPool, session_id: i32) -> Result<MissionStats, sqlx::Error> {
    let row = sqlx::query_as::<_, MissionStatsRow>(
        "SELECT
            COUNT(*)                                                                AS total,
            COUNT(*) FILTER (WHERE status = 'COMPLETED')                           AS completed,
            COUNT(*) FILTER (WHERE status = 'FAILED')                              AS failed,
            AVG(EXTRACT(EPOCH FROM (completed_at - started_at)))
                FILTER (WHERE completed_at IS NOT NULL AND started_at IS NOT NULL) AS avg_duration_secs
         FROM missions WHERE session_id = $1",
    )
    .bind(session_id)
    .fetch_one(pool)
    .await?;

    Ok(MissionStats {
        total: row.total,
        completed: row.completed,
        failed: row.failed,
        avg_duration_secs: row.avg_duration_secs,
    })
}

pub async fn fetch_event_count(pool: &PgPool, session_id: i32) -> Result<i64, sqlx::Error> {
    let row: (i64,) = sqlx::query_as(
        "SELECT COUNT(*) FROM cart_status_log WHERE session_id = $1",
    )
    .bind(session_id)
    .fetch_one(pool)
    .await?;

    Ok(row.0)
}

/// 세션 집계 지표 (주문 + 미션 + 이벤트 수) 를 병렬로 조회
pub struct SessionStats {
    pub orders: OrderStats,
    pub missions: MissionStats,
    pub total_events: i64,
}

pub async fn fetch_session_stats(pool: &PgPool, session_id: i32) -> Result<SessionStats, sqlx::Error> {
    let (orders, missions, events) = tokio::join!(
        fetch_order_stats(pool, session_id),
        fetch_mission_stats(pool, session_id),
        fetch_event_count(pool, session_id),
    );

    Ok(SessionStats {
        orders: orders?,
        missions: missions?,
        total_events: events?,
    })
}
