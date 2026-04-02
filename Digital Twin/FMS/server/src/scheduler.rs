use std::collections::HashSet;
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
                // 주문이 들어오면 가용 카트가 있는 한 PENDING 주문을 모두 디스패치
                dispatch_all(&pool, &fms, &router).await;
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

/// PENDING 주문과 가용 카트가 남아있는 한 계속 디스패치.
/// new_order 이벤트, 미션 완료(IDLE 전환) 시 호출.
pub async fn dispatch_all(
    pool: &PgPool,
    fms: &FmsState,
    router: &CommandRouter,
) {
    let session_id = fms.session_id.load(std::sync::atomic::Ordering::Relaxed);
    if session_id == 0 {
        return;
    }

    loop {
        // 활성 미션이 있는 카트 목록
        let busy_carts: HashSet<i32> = fms.missions.read().await
            .by_cart.keys().copied().collect();

        // 가용 카트 선택
        let cart_id = match fms.carts.read().await.find_dispatchable_cart(MIN_BATTERY, &busy_carts) {
            Some(id) => id,
            None => break, // 가용 카트 없음
        };

        // PENDING 주문 1건 조회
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

        let order_id = match row {
            Some((id,)) => id,
            None => break, // PENDING 주문 없음
        };

        // 디스패치 실행
        if !try_dispatch_one(pool, fms, router, cart_id, order_id).await {
            // 경로 생성 실패 시에도 다음 주문 시도 (다른 카트/주문 조합은 성공할 수 있음)
            continue;
        }
    }
}

/// 특정 카트에 특정 주문을 디스패치. 성공 시 true 반환.
async fn try_dispatch_one(
    pool: &PgPool,
    fms: &FmsState,
    router: &CommandRouter,
    cart_id: i32,
    order_id: i32,
) -> bool {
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
        return false; // 이미 다른 트리거에서 처리됨
    }

    // 미션 생성 + DB INSERT
    let cmd = builder::build_mission(pool, fms, cart_id, order_id).await;

    match cmd {
        Some(cmd) => {
            let mission_id = cmd.mission_id.clone();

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
                true
            } else {
                eprintln!("미션 전송 실패: cart={cart_id} 연결 없음");
                rollback_order(pool, order_id).await;
                false
            }
        }
        None => {
            eprintln!("미션 생성 실패: order={order_id}");
            rollback_order(pool, order_id).await;
            false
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
