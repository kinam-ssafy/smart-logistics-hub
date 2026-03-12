use tonic::Status;
use tokio::sync::mpsc;

use crate::proto::fms_v1::MissionCommand;

pub struct CommandSender {
    pub tx: mpsc::Sender<Result<MissionCommand, Status>>,
}

impl CommandSender {
    /// MissionCommand 전송
    pub async fn send_mission(&self, cmd: MissionCommand) {
        if let Err(e) = self.tx.send(Ok(cmd)).await {
            eprintln!("MissionCommand 전송 실패: {}", e);
        }
    }
}
