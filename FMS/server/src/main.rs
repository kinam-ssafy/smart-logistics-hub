mod db;
mod proto;
mod service;
mod receiver;
mod sender;
mod state;
mod web;

use tonic::transport::Server;
use proto::fms_v1::fleet_management_server::FleetManagementServer;
use service::FmsService;

// gRPC: 0.0.0.0:8001
// Web (REST + WebSocket): TODO — 별도 포트 (예: 0.0.0.0:8080)
#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    let pool = db::init_pool().await;
    println!("DB 연결 완료 (pool max=10)");

    let addr = "0.0.0.0:8001".parse()?;
    println!("FMS gRPC 서버 시작: {}", addr);

    // TODO: WebState 생성 → Web 서버 동시 실행

    Server::builder()
        .add_service(FleetManagementServer::new(FmsService { pool }))
        .serve(addr)
        .await?;

    Ok(())
}
