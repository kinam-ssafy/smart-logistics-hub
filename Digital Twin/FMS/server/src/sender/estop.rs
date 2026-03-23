use crate::proto::fms_v1::{MissionCommand, CommandType};
use super::CommandRouter;

impl CommandRouter {
    /// 긴급 정지 명령 전송
    pub async fn send_estop(&self, cart_id: i32) {
        let cmd = MissionCommand {
            cart_id,
            command_type: CommandType::CmdEstop as i32,
            ..Default::default()
        };
        self.send_to_cart(cart_id, cmd).await;
    }

    /// 정지 해제 및 미션 재개 명령 전송
    pub async fn send_resume(&self, cart_id: i32) {
        let cmd = MissionCommand {
            cart_id,
            command_type: CommandType::CmdResume as i32,
            ..Default::default()
        };
        self.send_to_cart(cart_id, cmd).await;
    }
}
