use std::time::Duration;
use sqlx::postgres::PgPoolOptions;
use sqlx::PgPool;

/// 전역 DB 커넥션 풀 초기화
/// DATABASE_URL 환경변수에서 연결 문자열을 읽어 PgPool을 생성.
pub async fn init_pool() -> PgPool {
    let url = std::env::var("DATABASE_URL")
        .unwrap_or_else(|_| "postgres://fms:***REDACTED***@127.0.0.1:5432/fms".to_string());

    PgPoolOptions::new()
        .max_connections(10)
        .acquire_timeout(Duration::from_secs(10))
        .connect(&url)
        .await
        .expect("DB 연결 실패")
}
