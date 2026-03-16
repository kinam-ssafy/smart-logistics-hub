use fms_sever::db;
use fms_sever::proto::fms_v1::fleet_management_server::FleetManagementServer;
use fms_sever::service::FmsService;
use fms_sever::state::FleetState;
use fms_sever::web::WebState;
use tonic::transport::Server;

// gRPC: 0.0.0.0:8001
// Web (REST + WebSocket): TODO — 별도 포트 (예: 0.0.0.0:8080)
#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    let pool = db::init_pool().await;
    println!("DB 연결 완료 (pool max=10)");

    let fleet = FleetState::new();
    let web = WebState::new();

    let addr = "0.0.0.0:8001".parse()?;
    println!("FMS gRPC 서버 시작: {}", addr);

    // TODO: web.clone()을 axum 웹 서버에도 전달 (WebSocket 엔드포인트)

    Server::builder()
        .add_service(FleetManagementServer::new(FmsService { pool, fleet, web }))
        .serve(addr)
        .await?;

    Ok(())
}
