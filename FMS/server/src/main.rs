use fms_sever::db;
use fms_sever::proto::fms_v1::fleet_management_server::FleetManagementServer;
use fms_sever::sender::CommandRouter;
use fms_sever::service::FmsService;
use fms_sever::state::{FmsState, flush};
use fms_sever::web::WebState;
use tonic::transport::Server;

// gRPC: 0.0.0.0:8001
// Web (REST + WebSocket): TODO — 별도 포트 (예: 0.0.0.0:8080)
#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    let pool = db::init_pool().await;
    println!("DB 연결 완료 (pool max=10)");

    let fms = FmsState::new();
    let web = WebState::new();
    let router = CommandRouter::new();

    // 세션 시작
    let session_name = format!("session_{}", chrono::Local::now().format("%Y%m%d_%H%M%S"));
    flush::start_session(&pool, &fms, &session_name).await;

    let addr = "0.0.0.0:8001".parse()?;
    println!("FMS gRPC 서버 시작: {}", addr);

    // shutdown 시그널 (Ctrl+C)
    let pool_shutdown = pool.clone();
    let fms_shutdown = fms.clone();

    let grpc_server = Server::builder()
        .add_service(FleetManagementServer::new(FmsService {
            pool: pool.clone(),
            fms: fms.clone(),
            web,
            router: router.clone(),
        }))
        .serve_with_shutdown(addr, async {
            tokio::signal::ctrl_c().await.ok();
            println!("\nshutdown 신호 수신, 세션 저장 중...");
            flush::finish_session(&pool_shutdown, &fms_shutdown).await;
        });

    // TODO: axum 웹 서버도 tokio::select! 로 동시 실행

    grpc_server.await?;

    Ok(())
}
