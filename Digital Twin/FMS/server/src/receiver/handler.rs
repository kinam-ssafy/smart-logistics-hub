use tonic::{Status, Streaming};
use tokio::sync::mpsc;
use tokio_stream::StreamExt;
use sqlx::PgPool;

use crate::proto::fms_v1::{CartState, CartStatus, MissionCommand};
use crate::sender::CommandRouter;
use crate::state::FmsState;
use crate::web::WebState;
use super::process::process_status;

pub struct CartStatusHandler;

impl CartStatusHandler {
    /// CartStatus 수신 루프 - tokio::spawn 내부에서 실행.
    /// stream을 제네릭으로 받아 테스트에서 일반 스트림 주입 가능.
    pub async fn run<S>(
        pool: PgPool,
        fms: FmsState,
        web: WebState,
        mut stream: S,
        tx: mpsc::Sender<Result<MissionCommand, Status>>,
        router: Option<CommandRouter>,
    ) where
        S: tokio_stream::Stream<Item = Result<CartStatus, Status>> + Unpin + Send,
    {
        let mut cart_id: Option<i32> = None;
        let mut last_log_time = tokio::time::Instant::now();

        while let Some(Ok(status)) = stream.next().await {
            // 주기적 로깅 (2초마다 콘솔 출력)
            if last_log_time.elapsed().as_secs() >= 2 {
                eprintln!("[gRPC][Cart-{}] Pos: ({:.2}, {:.2}) Yaw: {:.2} State: {}", 
                    status.cart_id, status.x, status.y, status.yaw, status.state
                );
                last_log_time = tokio::time::Instant::now();
            }
            // 첫 메시지에서 cart_id 확인 → CommandRouter에 등록
            if cart_id.is_none() {
                cart_id = Some(status.cart_id);
                if let Some(ref r) = router {
                    r.register(status.cart_id, tx.clone()).await;
                }
            }

            // 1. 이벤트 처리 — 이전 캐시 상태와 비교해야 하므로 update() 보다 먼저 실행
            if let Some(cmd) = process_status(&pool, &fms, &status).await {
                let _ = tx.send(Ok(cmd)).await;
            }

            // 2. 캐시 업데이트 — 단일 write lock으로 이전 상태/미션ID 반환
            let prev = fms.carts.write().await.update(&status);
            let prev_state      = prev.as_ref().map(|(s, _)| *s);
            let prev_mission_id = prev.as_ref().map(|(_, m)| m.as_str()).unwrap_or("");

            // 3. 디스패치 트리거 조건:
            //   a) 다른 상태 → IDLE 전환
            //   b) 이미 IDLE인데 current_mission_id가 비워짐
            //      (미션 완료 직후 카트가 IDLE + 미션ID 동시에 보내다가
            //       다음 tick에 미션ID를 지우는 타이밍 이슈 보완)
            let became_idle = status.state == CartState::Idle as i32
                && prev_state.map_or(true, |s| s != CartState::Idle as i32);
            let mission_cleared = status.state == CartState::Idle as i32
                && status.current_mission_id.is_empty()
                && !prev_mission_id.is_empty();

            if became_idle || mission_cleared {
                if let Some(ref r) = router {
                    let pool2 = pool.clone();
                    let fms2 = fms.clone();
                    let r2 = r.clone();
                    tokio::spawn(async move {
                        crate::scheduler::try_dispatch(&pool2, &fms2, &r2, None).await;
                    });
                }
            }

            // 4. WebSocket 클라이언트에 브로드캐스트 (수신자 없으면 무시)
            let _ = web.cart_tx.send(status.clone());
        }

        // 스트림 종료 → CommandRouter에서 제거
        if let (Some(id), Some(r)) = (cart_id, router) {
            r.unregister(id).await;
        }
    }

    /// service.rs에서 Streaming<CartStatus>를 넘길 때 사용하는 래퍼
    pub async fn run_streaming(
        pool: PgPool,
        fms: FmsState,
        web: WebState,
        stream: Streaming<CartStatus>,
        tx: mpsc::Sender<Result<MissionCommand, Status>>,
        router: CommandRouter,
    ) {
        Self::run(pool, fms, web, stream, tx, Some(router)).await;
    }
}
