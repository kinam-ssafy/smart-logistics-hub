# FMS Server

Rust 기반 단일 프로세스 서버.
로봇(ROS2) / Unity와의 gRPC 통신, 웹 프론트엔드와의 REST + WebSocket 통신을 하나의 프로세스에서 처리한다.

---

## 아키텍처

```
┌─────────────────────────────────────────────────┐
│               FMS Server (단일 프로세스)           │
│                                                  │
│   ┌─────────────────┐   ┌─────────────────────┐ │
│   │   tonic (gRPC)  │   │   axum (REST / WS)  │ │
│   │     :8001       │   │       :8080         │ │
│   └────────┬────────┘   └──────────┬──────────┘ │
│            │                       │            │
│            └──────────┬────────────┘            │
│                       │                         │
│               Arc<AppState>                     │
│         (카트 상태, 미션 상태 등 공유)             │
│                                                  │
└─────────────────────────────────────────────────┘
              ↑                       ↑
       Robot / Unity             Web Frontend
         (gRPC)                (REST + WebSocket)
```

---

## 포트 구성

| 포트 | 프로토콜 | 대상 | 용도 |
|------|----------|------|------|
| 8001 | gRPC | ROS2 로봇, Unity | 카트 상태 수신, 미션 명령 송신 |
| 8080 | REST + WebSocket | 웹 프론트엔드 | 상태 조회, 미션 생성, 실시간 푸시 |

---

## 데이터 흐름

```
Robot → CartStatus (gRPC 수신)
  └→ receiver.rs : 상태 파싱 및 판단
      └→ AppState 업데이트 + DB 기록
          └→ broadcast channel
              └→ WebSocket → 웹 프론트엔드 (실시간)
```

```
웹 프론트엔드 → REST POST /missions
  └→ 미션 생성 및 DB 저장
      └→ MissionCommand 생성
          └→ gRPC sender → Robot
```

---

## 구현 계획

### 현재 완료
- [x] tonic gRPC 서버 (`ControlStream` 양방향 스트리밍)
- [x] `CartStatusHandler` (receiver.rs) — CartStatus 수신 루프
- [x] `CommandSender` (sender.rs) — MissionCommand 송신

### 예정
- [ ] `AppState` 구조체 — `Arc`로 gRPC / axum 양쪽에 공유
- [ ] axum REST API — 카트 목록, 미션 생성 등
- [ ] axum WebSocket — 카트 상태 실시간 브로드캐스트
- [ ] PostgreSQL 연동 (sqlx) — 카트 상태 로그, 미션 이력 저장

---

## REST API (예정)

| Method | Path | 설명 |
|--------|------|------|
| GET | `/carts` | 전체 카트 상태 목록 |
| GET | `/carts/:id` | 특정 카트 상태 |
| POST | `/missions` | 미션 생성 및 카트에 전송 |
| GET | `/missions` | 미션 이력 조회 |
| POST | `/carts/:id/estop` | 긴급 정지 |

## WebSocket (예정)

| Path | 방향 | 설명 |
|------|------|------|
| `ws://host:8080/ws/carts` | 서버 → 프론트 | 전체 카트 상태 실시간 브로드캐스트 |

전송 형식: JSON
```json
{
  "cart_id": 1,
  "x": 12.3,
  "y": -45.6,
  "yaw": 0.0,
  "state": "CART_STATE_MOVING",
  "battery_level": 87.5
}
```

---

## 실행

```bash
cd server
cargo run
```

- gRPC: `0.0.0.0:8001`
- REST + WebSocket: `0.0.0.0:8080`
