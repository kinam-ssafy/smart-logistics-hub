use tonic::{Status, Streaming};
use tokio::sync::mpsc;
use tokio_stream::StreamExt;
use sqlx::PgPool;

use crate::proto::fms_v1::{CartStatus, MissionCommand};
use crate::sender::CommandSender;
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
    ) where
        S: tokio_stream::Stream<Item = Result<CartStatus, Status>> + Unpin + Send,
    {
        while let Some(Ok(status)) = stream.next().await {
            // 1. 이벤트 처리 — 이전 캐시 상태와 비교해야 하므로 update() 보다 먼저 실행
            if let Some(cmd) = process_status(&pool, &fms, &status).await {
                let sender = CommandSender { tx: tx.clone() };
                sender.send_mission(cmd).await;
            }

            // 2. 캐시 업데이트 (이벤트 처리 완료 후)
            fms.carts.write().await.update(&status);

            // 3. WebSocket 클라이언트에 브로드캐스트 (수신자 없으면 무시)
            let _ = web.cart_tx.send(status.clone());
        }
    }

    /// service.rs에서 Streaming<CartStatus>를 넘길 때 사용하는 래퍼
    pub async fn run_streaming(
        pool: PgPool,
        fms: FmsState,
        web: WebState,
        stream: Streaming<CartStatus>,
        tx: mpsc::Sender<Result<MissionCommand, Status>>,
    ) {
        Self::run(pool, fms, web, stream, tx).await;
    }
}
