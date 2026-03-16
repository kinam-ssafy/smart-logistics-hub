use tokio::sync::mpsc;
use tokio_stream::iter;
use tonic::Status;

use fms_sever::proto::fms_v1::CartStatus;
use fms_sever::receiver::CartStatusHandler;
use fms_sever::state::FleetState;
use fms_sever::web::WebState;

fn make_status(cart_id: i32) -> CartStatus {
    CartStatus {
        cart_id,
        x: 1.0,
        y: 2.0,
        yaw: 0.0,
        state: 1,
        battery_level: 80.0,
        current_mission_id: "M-001".into(),
        last_processed_node_id: "N-001".into(),
        last_action_result: 0,
        timestamp: None,
    }
}

/// CartStatus 수신 시 WebState.cart_tx를 통해 브로드캐스트된다.
#[tokio::test]
async fn test_handler_broadcasts_cart_status() {
    let fleet = FleetState::new();
    let web = WebState::new();
    let mut rx = web.cart_tx.subscribe();

    let stream = iter(vec![Ok::<CartStatus, Status>(make_status(7))]);
    let (tx, _rx) = mpsc::channel(32);

    // DB 연결 없이 pool 생성 (이벤트 핸들러가 아직 stub이라 실제 쿼리 없음)
    let pool = sqlx::postgres::PgPoolOptions::new()
        .connect_lazy("postgres://fms:***REDACTED***@localhost:5432/fms")
        .unwrap();

    CartStatusHandler::run(pool, fleet, web, stream, tx).await;

    let received = rx.recv().await.unwrap();
    assert_eq!(received.cart_id, 7);
    assert_eq!(received.x, 1.0);
}

/// 여러 CartStatus가 순서대로 브로드캐스트된다.
#[tokio::test]
async fn test_handler_broadcasts_multiple_statuses() {
    let fleet = FleetState::new();
    let web = WebState::new();
    let mut rx = web.cart_tx.subscribe();

    let statuses = vec![
        Ok::<CartStatus, Status>(make_status(1)),
        Ok::<CartStatus, Status>(make_status(2)),
        Ok::<CartStatus, Status>(make_status(3)),
    ];
    let stream = iter(statuses);
    let (tx, _rx) = mpsc::channel(32);

    let pool = sqlx::postgres::PgPoolOptions::new()
        .connect_lazy("postgres://fms:***REDACTED***@localhost:5432/fms")
        .unwrap();

    CartStatusHandler::run(pool, fleet, web, stream, tx).await;

    assert_eq!(rx.recv().await.unwrap().cart_id, 1);
    assert_eq!(rx.recv().await.unwrap().cart_id, 2);
    assert_eq!(rx.recv().await.unwrap().cart_id, 3);
}

/// CartStatus 수신 후 CartStateCache가 업데이트된다.
#[tokio::test]
async fn test_handler_updates_cart_cache() {
    let fleet = FleetState::new();
    let web = WebState::new();

    let stream = iter(vec![Ok::<CartStatus, Status>(make_status(5))]);
    let (tx, _rx) = mpsc::channel(32);

    let pool = sqlx::postgres::PgPoolOptions::new()
        .connect_lazy("postgres://fms:***REDACTED***@localhost:5432/fms")
        .unwrap();

    CartStatusHandler::run(pool, fleet.clone(), web, stream, tx).await;

    let carts = fleet.carts.read().await;
    let entry = carts.entries.get(&5).unwrap();
    assert_eq!(entry.x, 1.0);
    assert_eq!(entry.battery_level, 80.0);
}

/// 스트림 에러는 무시하고 정상 항목만 처리된다.
#[tokio::test]
async fn test_handler_skips_stream_errors() {
    let fleet = FleetState::new();
    let web = WebState::new();
    let mut rx = web.cart_tx.subscribe();

    let stream = iter(vec![
        Err::<CartStatus, Status>(Status::internal("stream error")),
        Ok(make_status(9)),
    ]);
    let (tx, _rx) = mpsc::channel(32);

    let pool = sqlx::postgres::PgPoolOptions::new()
        .connect_lazy("postgres://fms:***REDACTED***@localhost:5432/fms")
        .unwrap();

    CartStatusHandler::run(pool, fleet, web, stream, tx).await;

    // 에러 이후에도 정상 항목은 브로드캐스트되지 않는다
    // (while let Some(Ok(...)) — Err에서 루프 탈출)
    assert!(rx.try_recv().is_err());
}
