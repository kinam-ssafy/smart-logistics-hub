use fms_sever::auth::grpc_auth;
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
    // .env 파일 로드 (파일 없으면 무시, 환경변수가 이미 있으면 덮어쓰지 않음)
    if let Ok(contents) = std::fs::read_to_string(".env") {
        for line in contents.lines() {
            let line = line.trim();
            if line.is_empty() || line.starts_with('#') { continue; }
            if let Some((k, v)) = line.split_once('=') {
                if std::env::var(k.trim()).is_err() {
                    // SAFETY: 멀티스레드 시작 전(main 진입 직후)에만 호출
                    unsafe { std::env::set_var(k.trim(), v.trim()); }
                }
            }
        }
    }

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

    // ── 1-1. 예약 테이블 cleanup (30초 주기) ──
    {
        let fms_c = fms.clone();
        tokio::spawn(async move {
            let mut interval = tokio::time::interval(std::time::Duration::from_secs(30));
            loop {
                interval.tick().await;
                let t_now = fms_c.now_t();
                let mut table = fms_c.reservations.write().await;
                let before = table.len();
                table.cleanup(t_now);
                let after = table.len();
                if before != after {
                    eprintln!("[cleanup] 예약 정리: {} → {} (삭제 {})", before, after, before - after);
                }
            }
        });
    }

    // ── 2. gRPC 서버 (0.0.0.0:8001) ──
    let grpc_addr = "0.0.0.0:8001".parse()?;
    let svc = FleetManagementServer::with_interceptor(
        FmsService {
            pool: pool.clone(),
            fms: fms.clone(),
            web: web.clone(),
            router: router.clone(),
        },
        grpc_auth,
    );
    let grpc_server = Server::builder()
        .add_service(svc)
        .serve_with_shutdown(grpc_addr, shutdown_signal());

    // ── 3. axum 웹 서버 (0.0.0.0:8080) ──
    let app_state = AppState::new(pool.clone(), web, fms.clone(), router.clone());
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
