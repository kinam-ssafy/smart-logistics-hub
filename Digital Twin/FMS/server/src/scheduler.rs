use sqlx::PgPool;
use sqlx::postgres::PgListener;

use crate::sender::CommandRouter;
use crate::sender::mission::builder;
use crate::state::{FmsState, ActiveMission, ActiveNode};
use crate::state::flush;

/// 배터리 임계값 — 이 값 이상인 IDLE 카트만 미션 배정 대상
const MIN_BATTERY: f32 = 20.0;

/// PgListener를 구동하여 3개 채널을 구독.
/// tokio::spawn으로 호출.
pub async fn run(pool: PgPool, fms: FmsState, router: CommandRouter) {
    let mut listener = match PgListener::connect_with(&pool).await {
        Ok(l) => l,
        Err(e) => {
            eprintln!("PgListener 연결 실패: {e}");
            return;
        }
    };

    if let Err(e) = listener.listen_all(["new_session", "new_order", "end_session"]).await {
        eprintln!("PgListener 채널 구독 실패: {e}");
        return;
    }

    println!("스케줄러 리스너 시작 (new_session, new_order, end_session)");

    loop {
        let notification = match listener.recv().await {
            Ok(n) => n,
            Err(e) => {
                eprintln!("PgListener 수신 에러: {e}");
                continue;
            }
        };

        match notification.channel() {
            "new_session" => {
                if let Ok(session_id) = notification.payload().parse::<i32>() {
                    fms.session_id.store(session_id, std::sync::atomic::Ordering::Relaxed);
                    println!("세션 시작 감지: session_id={session_id}");
                }
            }
            "new_order" => {
                if let Ok(order_id) = notification.payload().parse::<i32>() {
                    try_dispatch(&pool, &fms, &router, Some(order_id)).await;
                }
            }
            "end_session" => {
                if let Ok(session_id) = notification.payload().parse::<i32>() {
                    let current = fms.session_id.load(std::sync::atomic::Ordering::Relaxed);
                    if current == session_id {
                        println!("세션 종료 감지: session_id={session_id}, 이벤트 flush 시작");
                        flush::finish_session(&pool, &fms).await;
                    }
                }
            }
            _ => {}
        }
    }
}

/// 미션 발급 시도.
/// - `specific_order_id`: Some이면 해당 주문만, None이면 PENDING 주문 중 우선순위 높은 것 1건.
/// - IDLE + 배터리 충분한 카트가 없으면 아무것도 하지 않음 (다음 트리거 때 재시도).
pub async fn try_dispatch(
    pool: &PgPool,
    fms: &FmsState,
    router: &CommandRouter,
    specific_order_id: Option<i32>,
) {
    let session_id = fms.session_id.load(std::sync::atomic::Ordering::Relaxed);
    if session_id == 0 {
        return; // 활성 세션 없음
    }

    // IDLE + 배터리 충분 + 미션 없는 카트 선택
    let cart_id = match fms.carts.read().await.find_dispatchable_cart(MIN_BATTERY) {
        Some(id) => id,
        None => {
            println!("미션 대기: 가용 카트 없음 (IDLE + 배터리≥{}%)", MIN_BATTERY);
            return;
        }
    };

    // PENDING 주문 조회
    let order_id = match specific_order_id {
        Some(id) => id,
        None => {
            let row: Option<(i32,)> = sqlx::query_as(
                "SELECT order_id FROM orders \
                 WHERE session_id = $1 AND status = 'PENDING' \
                 ORDER BY priority DESC, created_at \
                 LIMIT 1",
            )
            .bind(session_id)
            .fetch_optional(pool)
            .await
            .ok()
            .flatten();

            match row {
                Some((id,)) => id,
                None => return, // PENDING 주문 없음
            }
        }
    };

    println!("미션 발급 시도: order={order_id} → cart={cart_id}");

    // 주문 상태를 PROCESSING으로 먼저 업데이트 (중복 발급 방지)
    let updated = sqlx::query(
        "UPDATE orders SET status = 'PROCESSING', assigned_at = NOW() \
         WHERE order_id = $1 AND status = 'PENDING'",
    )
    .bind(order_id)
    .execute(pool)
    .await;

    if updated.as_ref().map(|r| r.rows_affected()).unwrap_or(0) == 0 {
        return; // 이미 다른 트리거에서 처리됨
    }

    // 미션 생성 + DB INSERT
    let cmd = builder::build_mission(pool, fms, cart_id, order_id).await;

    match cmd {
        Some(cmd) => {
            let mission_id = cmd.mission_id.clone();

            // 노드 목록 출력
            let action_name = |a: i32| match a {
                0 => "MOVE",
                1 => "PICKUP",
                2 => "DROPOFF",
                3 => "CHARGE",
                4 => "HUMAN_ASSIST",
                5 => "RESTOCK",
                _ => "?",
            };
            let node_lines: Vec<String> = cmd.nodes.iter().enumerate().map(|(i, n)| {
                format!("  [{:02}] {} ({:.2}, {:.2}) {}",
                    i, n.node_id, n.target_x, n.target_y, action_name(n.action))
            }).collect();
            println!("[노드 목록] mission={} 총 {}개\n{}",
                mission_id, cmd.nodes.len(), node_lines.join("\n"));

            let active = ActiveMission {
                mission_id: mission_id.clone(),
                cart_id,
                order_id: Some(order_id),
                nodes: cmd.nodes.iter().map(|n| ActiveNode {
                    node_id: n.node_id.clone(),
                    target_x: n.target_x,
                    target_y: n.target_y,
                    action: n.action,
                    target_item: if n.target_item.is_empty() { None } else { Some(n.target_item.clone()) },
                    target_quantity: n.target_quantity,
                    target_floor: n.target_floor,
                }).collect(),
                current_node_index: 0,
            };

            if router.send_to_cart(cart_id, cmd).await {
                fms.missions.write().await.register(active);
                println!("미션 발급: order={order_id} → cart={cart_id} mission={mission_id}");
            } else {
                eprintln!("미션 전송 실패: cart={cart_id} 연결 없음");
                rollback_order(pool, order_id).await;
            }
        }
        None => {
            eprintln!("미션 생성 실패: order={order_id}");
            rollback_order(pool, order_id).await;
        }
    }
}

/// 미션 발급 실패 시 주문을 PENDING으로 되돌림
async fn rollback_order(pool: &PgPool, order_id: i32) {
    let _ = sqlx::query(
        "UPDATE orders SET status = 'PENDING', assigned_at = NULL WHERE order_id = $1",
    )
    .bind(order_id)
    .execute(pool)
    .await;
}
