use tonic::{Request, Response, Status, Streaming};
use tokio::sync::mpsc;
use tokio_stream::wrappers::ReceiverStream;
use sqlx::PgPool;

use crate::proto::fms_v1::{
    fleet_management_server::FleetManagement,
    CartStatus, MissionCommand,
};
use crate::receiver::CartStatusHandler;
use crate::sender::CommandRouter;
use crate::state::FmsState;
use crate::web::WebState;

pub struct FmsService {
    pub pool: PgPool,
    pub fms: FmsState,
    pub web: WebState,
    pub router: CommandRouter,
}

#[tonic::async_trait]
impl FleetManagement for FmsService {
    type ControlStreamStream = ReceiverStream<Result<MissionCommand, Status>>;

    async fn control_stream(
        &self,
        request: Request<Streaming<CartStatus>>,
    ) -> Result<Response<Self::ControlStreamStream>, Status> {
        let peer = request.remote_addr()
            .map(|a| a.to_string())
            .unwrap_or_else(|| "unknown".to_string());
        eprintln!("[gRPC][CONN] ControlStream 연결됨 | peer={peer}");

        let in_stream = request.into_inner();
        let (tx, rx) = mpsc::channel(32);

        tokio::spawn(CartStatusHandler::run_streaming(
            self.pool.clone(),
            self.fms.clone(),
            self.web.clone(),
            in_stream,
            tx,
            self.router.clone(),
        ));

        Ok(Response::new(ReceiverStream::new(rx)))
    }
}
