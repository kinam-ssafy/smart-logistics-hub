use std::time::SystemTime;
use fms_sever::state::{FmsState, CartEventLog, EventType, flush};

async fn test_pool() -> sqlx::PgPool {
    sqlx::postgres::PgPoolOptions::new()
        .max_connections(2)
        .connect("postgres://fms:***REDACTED***@localhost:5432/fms")
        .await
        .expect("DB 연결 실패 — docker-compose up db 필요")
}

fn make_event(cart_id: i32) -> CartEventLog {
    CartEventLog {
        cart_id,
        event_type: EventType::StateChange,
        x: 1.0,
        y: 2.0,
        state: "CART_STATE_MOVING".into(),
        battery_level: 80.0,
        current_mission_id: "M-001".into(),
        last_node_id: "N-001".into(),
        last_action_result: String::new(),
        recorded_at: SystemTime::now(),
    }
}

/// 테스트용 카트 생성 (FK 제약 조건 충족)
async fn ensure_test_cart(pool: &sqlx::PgPool, cart_id: i32) {
    sqlx::query("INSERT INTO carts (cart_id) VALUES ($1) ON CONFLICT DO NOTHING")
        .bind(cart_id)
        .execute(pool)
        .await
        .unwrap();
}

/// 테스트 데이터 정리
async fn cleanup(pool: &sqlx::PgPool, session_id: i32) {
    sqlx::query("DELETE FROM cart_status_log WHERE session_id = $1")
        .bind(session_id).execute(pool).await.ok();
    sqlx::query("DELETE FROM simulation_sessions WHERE session_id = $1")
        .bind(session_id).execute(pool).await.ok();
}

/// start_session → simulation_sessions에 레코드 생성, session_id > 0
#[tokio::test]
async fn test_start_session_creates_record() {
    let pool = test_pool().await;
    let fms = FmsState::new();

    let session_id = flush::start_session(&pool, &fms, "test_session").await;
    assert!(session_id > 0);

    // FmsState에 session_id 저장됐는지 확인
    let stored = fms.session_id.load(std::sync::atomic::Ordering::Relaxed);
    assert_eq!(stored, session_id);

    // DB에 레코드 존재 확인
    let status: String = sqlx::query_scalar(
        "SELECT status FROM simulation_sessions WHERE session_id = $1"
    )
    .bind(session_id)
    .fetch_one(&pool)
    .await
    .unwrap();
    assert_eq!(status, "RUNNING");

    cleanup(&pool, session_id).await;
}

/// 이벤트 3건 push 후 finish_session → cart_status_log에 3건 bulk INSERT
#[tokio::test]
async fn test_finish_session_bulk_inserts_events() {
    let pool = test_pool().await;
    let fms = FmsState::new();

    ensure_test_cart(&pool, 901).await;
    ensure_test_cart(&pool, 902).await;

    let session_id = flush::start_session(&pool, &fms, "test_bulk").await;

    // 이벤트 3건 push
    fms.push_event(make_event(901)).await;
    fms.push_event(make_event(902)).await;
    fms.push_event(make_event(901)).await;

    flush::finish_session(&pool, &fms).await;

    // cart_status_log에 3건 존재
    let count: i64 = sqlx::query_scalar(
        "SELECT COUNT(*) FROM cart_status_log WHERE session_id = $1"
    )
    .bind(session_id)
    .fetch_one(&pool)
    .await
    .unwrap();
    assert_eq!(count, 3);

    cleanup(&pool, session_id).await;
}

/// finish_session 후 세션 status = 'COMPLETED'
#[tokio::test]
async fn test_finish_session_marks_completed() {
    let pool = test_pool().await;
    let fms = FmsState::new();

    let session_id = flush::start_session(&pool, &fms, "test_complete").await;

    flush::finish_session(&pool, &fms).await;

    let status: String = sqlx::query_scalar(
        "SELECT status FROM simulation_sessions WHERE session_id = $1"
    )
    .bind(session_id)
    .fetch_one(&pool)
    .await
    .unwrap();
    assert_eq!(status, "COMPLETED");

    // finished_at이 설정됨
    let has_finished_at: bool = sqlx::query_scalar(
        "SELECT finished_at IS NOT NULL FROM simulation_sessions WHERE session_id = $1"
    )
    .bind(session_id)
    .fetch_one(&pool)
    .await
    .unwrap();
    assert!(has_finished_at);

    cleanup(&pool, session_id).await;
}

/// 이벤트 0건이어도 에러 없이 종료
#[tokio::test]
async fn test_finish_session_empty_buffer_no_error() {
    let pool = test_pool().await;
    let fms = FmsState::new();

    let session_id = flush::start_session(&pool, &fms, "test_empty").await;

    // 이벤트 없이 바로 종료
    flush::finish_session(&pool, &fms).await;

    let count: i64 = sqlx::query_scalar(
        "SELECT COUNT(*) FROM cart_status_log WHERE session_id = $1"
    )
    .bind(session_id)
    .fetch_one(&pool)
    .await
    .unwrap();
    assert_eq!(count, 0);

    cleanup(&pool, session_id).await;
}
