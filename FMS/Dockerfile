# =============================================================
# Stage 1: Builder
#   - Rust toolchain + protoc 설치
#   - 의존성 레이어 캐싱 후 소스 빌드
# =============================================================
FROM rust:1.82-bookworm AS builder

# protoc (protobuf 컴파일러) 설치 — tonic-build가 빌드 시 필요
RUN apt-get update && apt-get install -y --no-install-recommends \
    protobuf-compiler \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# 의존성 레이어 캐시: Cargo.toml / Cargo.lock 만 먼저 복사하여
# 소스 변경 시 의존성 재다운로드를 방지
COPY Cargo.toml Cargo.lock ./

# 더미 src를 만들어 의존성만 선빌드 (캐시 레이어 확보)
RUN mkdir src && echo "fn main() {}" > src/main.rs \
    && cargo build --release \
    && rm -rf src

# 실제 소스 및 proto 파일 복사
COPY src ./src
COPY proto ./proto

# 타임스탬프 갱신으로 Cargo가 재빌드하도록 touch
RUN touch src/main.rs && cargo build --release

# =============================================================
# Stage 2: Runtime
#   - 빌드 산출물만 복사하여 최소 이미지 구성
# =============================================================
FROM debian:bookworm-slim AS runtime

# TLS / CA 인증서 (gRPC TLS 사용 시 필요)
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# 빌드된 바이너리 복사 (패키지명은 Cargo.toml의 name 필드와 일치해야 함)
COPY --from=builder /app/target/release/fms-sever .

# gRPC 포트
EXPOSE 8001

# 컨테이너 실행 진입점
ENTRYPOINT ["./fms-sever"]
