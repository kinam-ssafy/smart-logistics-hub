use tonic::{Request, Status};

/// gRPC 요청 metadata의 `x-auth-key` 헤더를 환경변수 GRPC_AUTH_KEY와 비교해
/// 일치하지 않으면 UNAUTHENTICATED 에러를 반환하는 인터셉터.
pub fn grpc_auth(req: Request<()>) -> Result<Request<()>, Status> {
    let expected = std::env::var("GRPC_AUTH_KEY").unwrap_or_default();

    // 클라이언트 IP 추출 (없으면 unknown)
    let peer = req.remote_addr()
        .map(|a| a.to_string())
        .unwrap_or_else(|| "unknown".to_string());

    match req.metadata().get("x-auth-key") {
        Some(v) if v.as_bytes() == expected.as_bytes() => {
            eprintln!("[gRPC][AUTH] OK   | peer={peer}");
            Ok(req)
        }
        Some(_) => {
            eprintln!("[gRPC][AUTH] FAIL | peer={peer} | 잘못된 x-auth-key");
            Err(Status::unauthenticated("invalid auth key"))
        }
        None => {
            eprintln!("[gRPC][AUTH] FAIL | peer={peer} | x-auth-key 헤더 없음");
            Err(Status::unauthenticated("missing auth key"))
        }
    }
}
