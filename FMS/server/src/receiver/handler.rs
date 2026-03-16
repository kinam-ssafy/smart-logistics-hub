use tonic::{Status, Streaming};
use tokio::sync::mpsc;
use tokio_stream::StreamExt;
use sqlx::PgPool;

use crate::proto::fms_v1::{CartStatus, MissionCommand};
use crate::sender::CommandSender;
use crate::state::FleetState;
use crate::web::WebState;
use super::process::process_status;

pub struct CartStatusHandler;

impl CartStatusHandler {
    /// CartStatus 수신 루프 - tokio::spawn 내부에서 실행.
    /// stream을 제네릭으로 받아 테스트에서 일반 스트림 주입 가능.
    pub async fn run<S>(
        pool: PgPool,
        fleet: FleetState,
        web: WebState,
        mut stream: S,
        tx: mpsc::Sender<Result<MissionCommand, Status>>,
    ) where
        S: tokio_stream::Stream<Item = Result<CartStatus, Status>> + Unpin + Send,
    {
        while let Some(Ok(status)) = stream.next().await {
            // 카트 상태를 메모리 캐시에 업데이트 (10Hz, DB 기록 안 함)
            fleet.carts.write().await.update(&status);

            // WebSocket 클라이언트에 브로드캐스트 (수신자 없으면 무시)
            let _ = web.cart_tx.send(status.clone());

            if let Some(cmd) = process_status(&pool, &fleet, &status).await {
                let sender = CommandSender { tx: tx.clone() };
                sender.send_mission(cmd).await;
            }
        }
    }

    /// service.rs에서 Streaming<CartStatus>를 넘길 때 사용하는 래퍼
    pub async fn run_streaming(
        pool: PgPool,
        fleet: FleetState,
        web: WebState,
        stream: Streaming<CartStatus>,
        tx: mpsc::Sender<Result<MissionCommand, Status>>,
    ) {
        Self::run(pool, fleet, web, stream, tx).await;
    }
}
