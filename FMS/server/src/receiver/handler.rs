use tonic::{Status, Streaming};
use tokio::sync::mpsc;
use sqlx::PgPool;

use crate::proto::fms_v1::{CartStatus, MissionCommand};
use crate::sender::CommandSender;
use super::process::process_status;

pub struct CartStatusHandler;

impl CartStatusHandler {
    /// CartStatus 수신 루프 - tokio::spawn 내부에서 실행
    pub async fn run(
        pool: PgPool,
        mut stream: Streaming<CartStatus>,
        tx: mpsc::Sender<Result<MissionCommand, Status>>,
    ) {
        while let Ok(Some(status)) = stream.message().await {
            println!(
                "[cart_{}] x={:.2} y={:.2} battery={:.1}% state={:?}",
                status.cart_id, status.x, status.y, status.battery_level, status.state
            );

            // TODO: WebSocket 브로드캐스트 (web::broadcast_cart_status)

            if let Some(cmd) = process_status(&pool, &status).await {
                let sender = CommandSender { tx: tx.clone() };
                sender.send_mission(cmd).await;
            }
        }
        println!("카트 연결 종료");
    }
}
