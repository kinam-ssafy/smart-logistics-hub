mod proto;
mod service;
mod receiver;
mod sender;

use tonic::transport::Server;
use proto::fms_v1::fleet_management_server::FleetManagementServer;
use service::FmsService;

// 0.0.0.0:8001 에서 gRPC 서버 실행
#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    let addr = "0.0.0.0:8001".parse()?;
    println!("FMS gRPC 서버 시작: {}", addr);

    Server::builder()
        .add_service(FleetManagementServer::new(FmsService::default()))
        .serve(addr)
        .await?;

    Ok(())
}
