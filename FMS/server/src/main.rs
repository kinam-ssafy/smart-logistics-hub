use fms_sever::db;
use fms_sever::proto::fms_v1::fleet_management_server::FleetManagementServer;
use fms_sever::sender::CommandRouter;
use fms_sever::service::FmsService;
use fms_sever::state::FmsState;
use fms_sever::web::{AppState, WebState};
use fms_sever::web::routes::build_router;
use tonic::transport::Server;
use tokio::net::TcpListener;

#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    eprintln!("[main] DB 연결 시도...");
    let pool = db::init_pool().await;
    eprintln!("[main] DB 연결 완료");

    let fms = FmsState::new();
    let web = WebState::new();
    let router = CommandRouter::new();

    // ── 1. 스케줄러 (PgListener) 백그라운드 실행 ──
    tokio::spawn(fms_sever::scheduler::run(
        pool.clone(),
        fms.clone(),
        router.clone(),
    ));

    // ── 2. gRPC 서버 (0.0.0.0:8001) ──
    let grpc_addr = "0.0.0.0:8001".parse()?;
    let grpc_server = Server::builder()
        .add_service(FleetManagementServer::new(FmsService {
            pool: pool.clone(),
            fms: fms.clone(),
            web: web.clone(),
            router: router.clone(),
        }))
        .serve_with_shutdown(grpc_addr, shutdown_signal());

    // ── 3. axum 웹 서버 (0.0.0.0:8080) ──
    let app_state = AppState::new(pool.clone(), web);
    let app = build_router(app_state);
    let web_listener = TcpListener::bind("0.0.0.0:8080").await?;

    eprintln!("[main] FMS 서버 시작");
    eprintln!("[main]   gRPC  : {}", grpc_addr);
    eprintln!("[main]   Web   : 0.0.0.0:8080");

    // ── 4. gRPC + Web 동시 실행, Ctrl+C로 종료 ──
    tokio::select! {
        res = grpc_server => {
            if let Err(e) = res {
                eprintln!("gRPC 서버 에러: {e}");
            }
        }
        res = axum::serve(web_listener, app).with_graceful_shutdown(shutdown_signal()) => {
            if let Err(e) = res {
                eprintln!("Web 서버 에러: {e}");
            }
        }
    }

    println!("서버 종료");
    Ok(())
}

async fn shutdown_signal() {
    tokio::signal::ctrl_c().await.ok();
    println!("\nCtrl+C 수신, 서버 종료 중...");
}
