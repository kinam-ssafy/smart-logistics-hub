use std::collections::HashMap;
use std::sync::Arc;
use tonic::Status;
use tokio::sync::{mpsc, RwLock};

use crate::proto::fms_v1::MissionCommand;

/// 카트별 MissionCommand 전송 채널 레지스트리
/// gRPC control_stream에서 카트 연결 시 등록, 연결 종료 시 제거.
/// 웹 핸들러에서 cart_id로 조회하여 미션 전송.
#[derive(Clone)]
pub struct CommandRouter {
    channels: Arc<RwLock<HashMap<i32, mpsc::Sender<Result<MissionCommand, Status>>>>>,
}

impl CommandRouter {
    pub fn new() -> Self {
        Self {
            channels: Arc::new(RwLock::new(HashMap::new())),
        }
    }

    /// 카트 연결 시 tx 등록
    pub async fn register(&self, cart_id: i32, tx: mpsc::Sender<Result<MissionCommand, Status>>) {
        self.channels.write().await.insert(cart_id, tx);
    }

    /// 카트 연결 종료 시 제거
    pub async fn unregister(&self, cart_id: i32) {
        self.channels.write().await.remove(&cart_id);
    }

    /// 특정 카트에 MissionCommand 전송
    pub async fn send_to_cart(&self, cart_id: i32, cmd: MissionCommand) -> bool {
        let channels = self.channels.read().await;
        if let Some(tx) = channels.get(&cart_id) {
            tx.send(Ok(cmd)).await.is_ok()
        } else {
            eprintln!("카트 {} 채널 없음 — 미연결 상태", cart_id);
            false
        }
    }

    /// 연결된 카트 ID 목록
    pub async fn connected_carts(&self) -> Vec<i32> {
        self.channels.read().await.keys().copied().collect()
    }
}
