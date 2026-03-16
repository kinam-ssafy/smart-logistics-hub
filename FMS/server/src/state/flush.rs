use sqlx::PgPool;
use super::{FmsState, EventType};

/// 세션 시작 — simulation_sessions INSERT, session_id를 FmsState에 저장
pub async fn start_session(pool: &PgPool, fms: &FmsState, name: &str) -> i32 {
    let session_id: i32 = sqlx::query_scalar(
        "INSERT INTO simulation_sessions (name, params) VALUES ($1, '{}') RETURNING session_id"
    )
    .bind(name)
    .fetch_one(pool)
    .await
    .expect("세션 생성 실패");

    fms.session_id.store(session_id, std::sync::atomic::Ordering::Relaxed);
    println!("세션 시작: session_id={}", session_id);
    session_id
}

/// 세션 종료 — 이벤트 버퍼를 cart_status_log에 bulk INSERT, 세션 상태 COMPLETED
pub async fn finish_session(pool: &PgPool, fms: &FmsState) {
    let session_id = fms.session_id.load(std::sync::atomic::Ordering::Relaxed);
    if session_id == 0 {
        println!("활성 세션 없음, flush 건너뜀");
        return;
    }

    let events = fms.drain_events().await;
    let event_count = events.len();

    // bulk INSERT (batch 단위로 나눠서 실행)
    for chunk in events.chunks(500) {
        let mut query = String::from(
            "INSERT INTO cart_status_log \
             (session_id, cart_id, event_type, x, y, state, battery_level, \
              current_mission_id, last_node_id, last_action_result, recorded_at) VALUES "
        );

        for (i, event) in chunk.iter().enumerate() {
            if i > 0 { query.push_str(", "); }
            let offset = i * 10;
            query.push_str(&format!(
                "(${}, ${}, ${}, ${}, ${}, ${}, ${}, ${}, ${}, ${}, NOW())",
                offset + 1, offset + 2, offset + 3, offset + 4, offset + 5,
                offset + 6, offset + 7, offset + 8, offset + 9, offset + 10,
            ));
        }

        let mut q = sqlx::query(&query);
        for event in chunk {
            q = q.bind(session_id)
                 .bind(event.cart_id)
                 .bind(event.event_type.as_str())
                 .bind(event.x as f64)
                 .bind(event.y as f64)
                 .bind(&event.state)
                 .bind(event.battery_level as f64)
                 .bind(&event.current_mission_id)
                 .bind(&event.last_node_id)
                 .bind(&event.last_action_result);
        }

        if let Err(e) = q.execute(pool).await {
            eprintln!("이벤트 로그 bulk INSERT 실패: {}", e);
        }
    }

    // 세션 상태 COMPLETED
    sqlx::query(
        "UPDATE simulation_sessions SET status = 'COMPLETED', finished_at = NOW() WHERE session_id = $1"
    )
    .bind(session_id)
    .execute(pool)
    .await
    .ok();

    fms.session_id.store(0, std::sync::atomic::Ordering::Relaxed);
    println!("세션 종료: session_id={}, 이벤트 {}건 저장", session_id, event_count);
}
