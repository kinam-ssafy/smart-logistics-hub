use tonic::{Status, Streaming};
use tokio::sync::mpsc;

use crate::proto::fms_v1::{CartStatus, MissionCommand};

pub struct CartStatusHandler;

impl CartStatusHandler {
    /// CartStatus 수신 루프 - tokio::spawn 내부에서 실행
    pub async fn run(
        mut stream: Streaming<CartStatus>,
        tx: mpsc::Sender<Result<MissionCommand, Status>>,
    ) {
        while let Ok(Some(status)) = stream.message().await {
            println!(
                "[{}] x={:.2} y={:.2} battery={:.1}% state={:?}",
                status.cart_id, status.x, status.y, status.battery_level, status.state
            );

            if let Some(cmd) = Self::process(&status) {
                let sender = crate::sender::CommandSender { tx: tx.clone() };
                sender.send_mission(cmd).await;
            }
        }
        println!("카트 연결 종료");
    }

    /// 미션 판단 순수 함수 (TODO: 실제 판단 로직 구현)
    pub fn process(_status: &CartStatus) -> Option<MissionCommand> {
        // TODO: 상태에 따라 MissionCommand 생성
        None
    }
}
