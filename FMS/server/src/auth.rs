use tonic::{Request, Status};

/// gRPC 요청 metadata의 `x-auth-key` 헤더를 환경변수 GRPC_AUTH_KEY와 비교해
/// 일치하지 않으면 UNAUTHENTICATED 에러를 반환하는 인터셉터.
pub fn grpc_auth(req: Request<()>) -> Result<Request<()>, Status> {
    let expected = std::env::var("GRPC_AUTH_KEY").unwrap_or_default();

    match req.metadata().get("x-auth-key") {
        Some(v) if v.as_bytes() == expected.as_bytes() => Ok(req),
        _ => Err(Status::unauthenticated("invalid auth key")),
    }
}
