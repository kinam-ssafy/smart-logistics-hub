# FMS 서버 아키텍처 종합 분석

## 한 줄 요약

**Rust로 작성된 Fleet Management System(차량 관리 시스템) 서버**로, 물류 창고의 로봇 카트들을 gRPC 양방향 스트리밍으로 제어하고, REST API + WebSocket으로 대시보드에 실시간 데이터를 제공합니다.

---

## 1. 전체 아키텍처

```mermaid
graph TB
    subgraph External["외부 시스템"]
        Cart["🤖 로봇 카트<br/>(Unity + ROS2)"]
        Dashboard["🖥️ 대시보드 웹<br/>(브라우저)"]
        SimScript["🐍 시뮬레이션 스크립트<br/>(Python)"]
    end

    subgraph FMS["FMS 서버 (Rust)"]
        gRPC["gRPC 서버<br/>:8001"]
        Axum["Web 서버 (Axum)<br/>:8080"]
        Scheduler["스케줄러<br/>(PgListener)"]

        subgraph Core["핵심 모듈"]
            Receiver["Receiver<br/>수신 처리"]
            Sender["Sender<br/>명령 발송"]
            State["State<br/>공유 상태"]
        end
    end

    DB[("PostgreSQL<br/>:5432")]

    Cart -- "CartStatus 스트림" --> gRPC
    gRPC -- "MissionCommand 스트림" --> Cart
    gRPC --> Receiver
    Sender --> gRPC

    Receiver --> State
    Sender --> State
    Scheduler --> Sender
    Scheduler --> State

    Dashboard -- "REST API / WebSocket" --> Axum
    Axum --> State
    Axum --> DB

    SimScript -- "직접 INSERT<br/>(세션/주문)" --> DB
    DB -- "pg_notify" --> Scheduler
    Receiver --> DB
    Sender --> DB
```

### 데이터 흐름 요약

| 방향 | 경로 | 내용 |
|------|------|------|
| 카트 → 서버 | gRPC `CartStatus` 스트림 | 위치(x,y), 상태, 배터리, 미션 진행상황 |
| 서버 → 카트 | gRPC `MissionCommand` 스트림 | 미션 지시, 긴급정지(E-Stop), 재개 |
| Python → DB | 직접 SQL INSERT | 시뮬레이션 세션, 주문 생성 |
| DB → 서버 | PostgreSQL `pg_notify` | 세션 시작/종료, 새 주문 알림 |
| 서버 → 대시보드 | WebSocket `/ws/carts` | 카트 실시간 상태 브로드캐스트 |
| 대시보드 → 서버 | REST API `/api/*` | 세션/주문/미션/재고 조회 |

---

## 2. gRPC란? 그리고 여기서 어떻게 구현됐나

### gRPC 기본 개념

**gRPC** (gRPC Remote Procedure Call)는 Google이 만든 고성능 원격 통신 프레임워크입니다.

| 항목 | REST API | gRPC |
|------|----------|------|
| **프로토콜** | HTTP/1.1 (텍스트) | HTTP/2 (바이너리) |
| **데이터 형식** | JSON (사람 읽기 가능) | Protocol Buffers (바이너리, 작고 빠름) |
| **스트리밍** | ❌ 없음 (요청-응답 1회) | ✅ 단방향/양방향 스트리밍 |
| **코드 생성** | 수동 | **.proto 파일에서 자동 생성** |
| **용도** | 웹 브라우저 ↔ 서버 | **서버 ↔ 서버, IoT 디바이스** |

> **⚠️ 이 프로젝트에서 gRPC를 쓰는 이유:**
> 로봇 카트가 **10Hz(초당 10번)** 로 위치와 상태를 보고하면서, 서버가 언제든 미션 명령을 내릴 수 있어야 하므로, **양방향 스트리밍**이 필수입니다.

### Protocol Buffers (.proto) 정의

gRPC의 핵심은 `.proto` 파일에서 시작합니다. `proto/fms.proto`에 모든 메시지와 서비스가 정의되어 있습니다:

```protobuf
// 핵심 서비스 — 양방향 스트리밍
service FleetManagement {
  rpc ControlStream(stream CartStatus) returns (stream MissionCommand);
}
```

- `stream CartStatus` → 카트가 **끊임없이** 상태를 보냄
- `returns (stream MissionCommand)` → 서버가 **필요할 때** 미션을 보냄
- 하나의 영구 연결(persistent connection)로 양쪽이 동시에 데이터를 주고받음

#### 주요 메시지

```
CartStatus (카트 → 서버)
├── cart_id          : 카트 ID
├── x, y, yaw        : 위치 + 방향
├── state            : IDLE / MOVING / AVOIDING / WORKING / CHARGING / ERROR
├── battery_level    : 0.0 ~ 100.0
├── current_mission_id / last_processed_node_id : 미션 진행상황
└── last_action_result : SUCCESS / PICKUP_FAILED / PATH_BLOCKED 등

MissionCommand (서버 → 카트)
├── mission_id       : 미션 고유 ID
├── nodes[]          : 순서대로 수행할 작업 목록
│   ├── node_id        : 작업 단위 ID
│   ├── target_x, y    : 목표 좌표
│   ├── action         : PICKUP / DROPOFF / CHARGE 등
│   └── target_item, quantity, floor : 상세 정보
├── cart_id          : 대상 카트
└── command_type     : CMD_MISSION / CMD_ESTOP / CMD_RESUME
```

### 빌드 과정: .proto → Rust 코드 자동 생성

```mermaid
flowchart LR
    A["proto/fms.proto"] -->|"tonic-build<br/>(build.rs에서 실행)"| B["target/.../fms.v1.rs<br/>(자동 생성)"]
    B -->|"tonic::include_proto!<br/>(proto.rs에서 포함)"| C["Rust 코드에서<br/>CartStatus, MissionCommand 등<br/>구조체로 사용 가능"]
```

`build.rs`가 `cargo build` 시 자동 실행되어, `.proto`를 Rust 구조체/trait으로 변환합니다.

### gRPC 서비스 구현

`src/service.rs`에서 `FleetManagement` trait을 구현합니다:

```rust
#[tonic::async_trait]
impl FleetManagement for FmsService {
    type ControlStreamStream = ReceiverStream<Result<MissionCommand, Status>>;

    async fn control_stream(
        &self,
        request: Request<Streaming<CartStatus>>,   // ← 카트의 상태 스트림
    ) -> Result<Response<Self::ControlStreamStream>, Status> {  // ← 서버의 명령 스트림
        let in_stream = request.into_inner();
        let (tx, rx) = mpsc::channel(32);  // 서버→카트 방향 채널

        tokio::spawn(CartStatusHandler::run_streaming(/* ... */));

        Ok(Response::new(ReceiverStream::new(rx)))
    }
}
```

**동작 방식:**
1. 카트가 연결하면 `control_stream()`이 호출됨
2. `mpsc::channel(32)`로 명령 전송 채널 생성
3. `CartStatusHandler::run_streaming()`을 별도 태스크로 생성 → 카트의 상태를 계속 수신
4. `rx`(수신 끝)를 스트림으로 감싸서 반환 → 서버가 `tx`로 보내는 메시지가 카트에 전달됨

---

## 3. 서버 내부 모듈 상세

### 3.1 진입점 — `src/main.rs`

```
main()
├── DB 커넥션 풀 초기화 (PgPool)
├── FmsState + WebState + CommandRouter 생성
├── tokio::spawn(scheduler::run())        ← PgListener 백그라운드
└── tokio::select! {
      gRPC 서버 (0.0.0.0:8001)           ← 카트 통신
      Axum 웹 서버 (0.0.0.0:8080)        ← 대시보드/REST
    }
```

`tokio::select!`는 두 서버를 **동시에** 실행하고, 하나가 종료(또는 Ctrl+C)되면 전체가 종료됩니다.

### 3.2 Receiver — 카트 상태 수신 처리

```
receiver/
├── handler.rs     ← 수신 루프 (메인 진입점)
├── process.rs     ← 이벤트 dispatcher
└── events/
    ├── state_change.rs    ← IDLE→MOVING 등 상태 전환 감지
    ├── action_result.rs   ← PICKUP_FAILED 등 액션 결과 감지
    └── mission_done.rs    ← 마지막 노드 완료 = 미션 완료 처리
```

`handler.rs`의 핵심 수신 루프:

```
while let Some(Ok(status)) = stream.next().await {
    1. process_status()    → 이전 캐시와 비교하여 이벤트 감지
    2. cache.update()      → 메모리 캐시 갱신
    3. IDLE 전환 시         → try_dispatch() 호출 (대기 주문 재시도)
    4. web.cart_tx.send()  → WebSocket 브로드캐스트
}
```

> **📌 순서가 중요합니다!** `process_status()`가 먼저 실행되어 *이전* 상태와 비교한 뒤, 그 다음에 `cache.update()`로 캐시를 갱신합니다. 반대가 되면 "변화"를 감지할 수 없습니다.

### 3.3 Sender — 명령 발송

```
sender/
├── command.rs     ← CommandRouter (카트별 채널 레지스트리)
├── estop.rs       ← 긴급정지 / 재개 명령
└── mission/
    ├── builder.rs        ← 주문 → MissionCommand 조립 (메인 진입점)
    ├── order_query.rs    ← PENDING 주문 라인 조회
    ├── tote_query.rs     ← 피킹 대상 Tote 좌표 조회
    ├── zone_query.rs     ← DROPOFF/CHARGE 존 좌표 조회
    ├── node_builder.rs   ← MissionNode 생성 (PICKUP/DROPOFF/CHARGE)
    └── mission_query.rs  ← missions + mission_nodes DB INSERT
```

**CommandRouter** — 카트 연결을 관리하는 채널 레지스트리:

```
CommandRouter { channels: HashMap<cart_id, mpsc::Sender<MissionCommand>> }
  ├── register(cart_id, tx)      ← 카트 gRPC 연결 시
  ├── unregister(cart_id)        ← 연결 종료 시
  ├── send_to_cart(cart_id, cmd) ← 미션 발급
  └── send_estop(cart_id)        ← 긴급정지
```

### 3.4 State — 공유 상태 레이어

모든 모듈(Receiver, Sender, Web, Scheduler)이 참조하는 **중앙 상태**입니다:

```rust
FmsState {
    carts:        Arc<RwLock<CartStateCache>>      // 카트별 마지막 상태 캐시
    missions:     Arc<RwLock<ActiveMissionMap>>     // 진행 중인 미션 목록
    event_buffer: Arc<RwLock<Vec<CartEventLog>>>    // 이벤트 로그 메모리 버퍼
    session_id:   Arc<AtomicI32>                    // 현재 시뮬레이션 세션 ID
}
```

- `Arc<RwLock<...>>` → 여러 비동기 태스크에서 **안전하게 동시 접근** 가능 (Rust의 동시성 안전 보장)
- `CartStateCache` → 카트별 마지막 상태를 메모리에 캐시. 상태 변화 감지, IDLE 카트 조회 등에 사용
- `event_buffer` → 이벤트 로그를 메모리에 쌓아두고, 세션 종료 시 한꺼번에 DB에 INSERT (성능 최적화)

### 3.5 Scheduler — 미션 자동 발급

`src/scheduler.rs`는 PostgreSQL의 `pg_notify` 메커니즘으로 **실시간 이벤트를 구독**합니다:

```
PgListener → 3개 채널 구독
├── "new_session"  → session_id 갱신
├── "new_order"    → try_dispatch() → 미션 발급 시도
└── "end_session"  → 이벤트 flush (메모리→DB 일괄 기록)
```

**`try_dispatch()` — 미션 발급 핵심 로직:**

```
1. 활성 세션 확인 (session_id != 0)
2. IDLE + 배터리 ≥ 20% + 미션 없는 카트 선택
3. PENDING 주문 1건 조회 (우선순위 DESC)
4. UPDATE orders SET status='PROCESSING' (CAS로 중복 방지)
5. build_mission() → MissionCommand 생성 + DB INSERT
6. CommandRouter.send_to_cart() → 카트에 전송
7. 실패 시 rollback_order() → 주문을 PENDING으로 복원
```

### 3.6 Web — REST API + WebSocket

```
web/
├── routes.rs    ← axum Router 조립
├── ws.rs        ← WebSocket(/ws/carts) — 실시간 카트 상태 스트리밍
├── state.rs     ← AppState (PgPool + WebState)
└── handlers/
    ├── sessions/   ← GET /api/sessions, /api/sessions/{id}/result, /compare
    └── dashboard/  ← GET /api/dashboard/orders, /missions, /carts, /inventory
```

**WebSocket 동작:**
1. 클라이언트가 `ws://server:8080/ws/carts`에 연결
2. `web.cart_tx.subscribe()`로 브로드캐스트 채널 구독
3. Receiver가 CartStatus를 받을 때마다 → `cart_tx.send()` → 모든 WebSocket 클라이언트에 JSON 전달

---

## 4. 사용 기술 스택 상세

### 🦀 Rust (프로그래밍 언어)

| 특징 | 설명 |
|------|------|
| **메모리 안전성** | GC 없이 컴파일 타임에 메모리 안전 보장 (소유권 시스템) |
| **제로 코스트 추상화** | 고수준 코드를 작성해도 C/C++ 수준의 성능 |
| **동시성 안전** | `Send`/`Sync` trait으로 데이터 레이스 컴파일 타임 방지 |

이 프로젝트에서는 Rust 2024 에디션 (최신)을 사용합니다.

---

### ⚡ Tokio (비동기 런타임)

Rust에는 `async/await` 문법은 있지만, 실제 **실행 엔진이 내장되어 있지 않습니다**. Tokio가 이 역할을 합니다.

```rust
#[tokio::main]                    // ← main 함수를 비동기로 실행
async fn main() { /* ... */ }
```

| 기능 | 이 프로젝트에서 | 사용 위치 |
|------|----------------|-----------|
| `tokio::spawn()` | 별도 태스크 생성 | 카트별 핸들러, 스케줄러 |
| `tokio::select!` | 여러 future 동시 실행 | gRPC + axum 동시 구동 |
| `tokio::sync::mpsc` | 비동기 채널 | CommandRouter (서버→카트 명령) |
| `tokio::sync::broadcast` | 1:N 브로드캐스트 채널 | WebSocket 상태 전파 |
| `tokio::sync::RwLock` | 비동기 읽기/쓰기 락 | FmsState 공유 상태 |
| `tokio::signal::ctrl_c` | 시그널 핸들링 | 서버 종료 |

---

### 📡 Tonic (gRPC 라이브러리)

Rust용 gRPC 프레임워크. HTTP/2 기반 양방향 스트리밍을 지원합니다.

```
빌드 타임: tonic-build → .proto → Rust trait + 구조체 코드
런타임:    tonic::transport::Server → gRPC 서버 실행
```

| 컴포넌트 | 역할 |
|----------|------|
| `tonic-build` | `.proto` → Rust 코드 자동 생성 (`build.rs`에서 실행) |
| `FleetManagementServer` | 자동 생성된 gRPC 서버 래퍼 |
| `FleetManagement` trait | 개발자가 구현해야 할 서비스 인터페이스 |
| `Streaming<CartStatus>` | 클라이언트의 스트리밍 입력 |
| `ReceiverStream` | 서버의 스트리밍 출력 (tokio 채널 → tonic 스트림 변환) |

---

### 📦 Prost (Protocol Buffers)

`.proto` 메시지의 **직렬화(serialize) / 역직렬화(deserialize)** 를 담당합니다.

- `prost` → `CartStatus`, `MissionCommand` 등 Rust 구조체 생성
- `prost-types` → `google.protobuf.Timestamp` 같은 Well-Known Types 지원

---

### 🌐 Axum (Web 프레임워크)

Tokio 팀이 만든 Web 프레임워크. REST API + WebSocket을 담당합니다.

```rust
Router::new()
    .route("/ws/carts", get(ws_cart_handler))          // WebSocket
    .route("/api/sessions", get(list_sessions))         // REST
    .route("/api/dashboard/orders", get(get_orders))    // REST
    .with_state(state)                                  // 공유 상태 주입
```

| 기능 | 설명 |
|------|------|
| `Router` | 라우팅 정의 |
| `WebSocketUpgrade` | WS 연결 업그레이드 핸들링 |
| `State<AppState>` | 핸들러에 공유 상태 자동 주입 |
| `tower-http` (CORS) | Cross-Origin 요청 허용 |

---

### 🗄️ SQLx + PostgreSQL (데이터베이스)

| 항목 | 값 |
|------|-----|
| 드라이버 | `sqlx` (비동기, 순수 Rust, 컴파일 타임 쿼리 검증 가능) |
| DB | PostgreSQL 15 |
| 커넥션 풀 | 최대 10개, 타임아웃 10초 |
| 특수 기능 | `pg_notify` — DB INSERT 트리거 → 서버에 실시간 알림 |

**DB 스키마** (`db/fms.sql`):
- `simulation_sessions` — 시뮬레이션 세션
- `orders` / `order_lines` — 주문 및 주문 아이템
- `missions` / `mission_nodes` — 미션 및 작업 노드
- `cart_status_log` — 이벤트 로그 (세션 종료 시 일괄 INSERT)
- `items` / `totes` / `shelf_slot_waypoints` / `map_zones` — 창고 마스터 데이터

**DB 쓰기 전략:**

```
실시간 위치         → 메모리 캐시 + WebSocket만 (DB 안 씀)
이벤트 로그         → 메모리 버퍼 → 세션 종료 시 bulk INSERT
미션 상태 변경      → 즉시 UPDATE (주문 추적에 필요)
주문/미션 생성      → 즉시 INSERT
```

---

### 🐳 Docker Compose (배포)

```yaml
services:
  db:      # PostgreSQL (포트 5432)
  server:  # FMS 서버 (포트 8001 gRPC)
```

`docker-compose up`으로 DB → 서버 순서로 기동됩니다 (`depends_on` + `healthcheck`).

---

### 🐍 Python 시뮬레이션 스크립트

`scripts/simulate.py` — FMS 서버를 테스트하기 위한 주문 생성 시뮬레이터:
1. DB에 시뮬레이션 세션 생성
2. 설정된 속도로 랜덤 주문 INSERT → `pg_notify`로 FMS에 알림
3. 모든 주문 처리 대기 (polling)
4. 세션 종료

---

## 5. 전체 시퀀스 다이어그램

```mermaid
sequenceDiagram
    participant Cart as 🤖 로봇 카트
    participant gRPC as gRPC 서버
    participant Handler as Receiver
    participant State as FmsState
    participant Sched as Scheduler
    participant DB as PostgreSQL
    participant WS as WebSocket
    participant Dash as 🖥️ 대시보드

    Cart->>gRPC: ControlStream 연결
    gRPC->>Handler: tokio::spawn(수신 루프)

    Note over DB,Sched: Python 스크립트가 주문 INSERT

    DB-->>Sched: pg_notify("new_order")
    Sched->>State: IDLE 카트 조회
    Sched->>DB: 미션 생성 INSERT
    Sched->>Cart: MissionCommand 전송

    loop 10Hz 상태 보고
        Cart->>Handler: CartStatus
        Handler->>State: 이벤트 감지 + 캐시 갱신
        Handler->>WS: cart_tx.send()
        WS->>Dash: JSON 실시간 전송
    end

    Cart->>Handler: 마지막 노드 완료
    Handler->>DB: missions UPDATE COMPLETED
    Handler->>State: ActiveMissionMap 제거
    Handler->>Sched: IDLE 전환 → try_dispatch()
```

---

## 6. 파일 구조 전체 맵

```
server/
├── proto/fms.proto          ← gRPC 메시지/서비스 정의
├── build.rs                 ← .proto → Rust 코드 변환
├── Cargo.toml               ← 의존성 관리
├── src/
│   ├── main.rs              ← 서버 진입점 (gRPC + axum 동시 실행)
│   ├── lib.rs               ← 모듈 선언
│   ├── proto.rs             ← 자동 생성 코드 include
│   ├── db.rs                ← PostgreSQL 커넥션 풀
│   ├── service.rs           ← gRPC FleetManagement 구현
│   ├── scheduler.rs         ← PgListener + 미션 자동 발급
│   ├── receiver/            ← 카트 상태 수신 처리
│   ├── sender/              ← 명령 발송 + 미션 생성
│   ├── state/               ← 공유 상태 (캐시/미션/이벤트)
│   └── web/                 ← REST API + WebSocket
└── tests/                   ← 62개 유닛 테스트
```
