use tonic::{Request, Response, Status, Streaming};
use tokio::sync::mpsc;
use tokio_stream::wrappers::ReceiverStream;
use sqlx::PgPool;

use crate::proto::fms_v1::{
    fleet_management_server::FleetManagement,
    CartStatus, MissionCommand,
};
use crate::receiver::CartStatusHandler;
use crate::state::FleetState;
use crate::web::WebState;

pub struct FmsService {
    pub pool: PgPool,
    pub fleet: FleetState,
    pub web: WebState,
}

#[tonic::async_trait]
impl FleetManagement for FmsService {
    type ControlStreamStream = ReceiverStream<Result<MissionCommand, Status>>;

    // 카트가 연결되면 호출됨. CartStatusHandler spawn + MissionCommand 스트림 반환
    async fn control_stream(
        &self,
        request: Request<Streaming<CartStatus>>,
    ) -> Result<Response<Self::ControlStreamStream>, Status> {
        let in_stream = request.into_inner();
        let (tx, rx) = mpsc::channel(32);

        tokio::spawn(CartStatusHandler::run_streaming(
            self.pool.clone(),
            self.fleet.clone(),
            self.web.clone(),
            in_stream,
            tx,
        ));

        Ok(Response::new(ReceiverStream::new(rx)))
    }
}
