use tonic::Status;
use tokio::sync::mpsc;

use crate::proto::fms_v1::{MissionCommand, CommandType};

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

    /// 긴급 정지 명령 전송
    pub async fn send_estop(&self, cart_id: String) {
        let cmd = MissionCommand {
            cart_id,
            command_type: CommandType::CmdEstop as i32,
            ..Default::default()
        };
        self.send_mission(cmd).await;
    }
}
