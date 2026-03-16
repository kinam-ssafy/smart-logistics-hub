# FMS 서버 구현 순서

## 전체 데이터 흐름 (완성 후 기준)

```
[로봇 카트]
    │  CartStatus (gRPC bidirectional stream)
    ▼
service.rs::control_stream()
    │  tokio::spawn
    ▼
receiver/handler.rs::CartStatusHandler::run()
    ├─ state/cart.rs::CartStateCache  → 이전 상태와 비교 (변화 감지)
    ├─ web/state.rs::WebState         → broadcast (→ WebSocket 클라이언트)
    └─ receiver/process.rs            → 이벤트 dispatcher
          ├─ events/state_change.rs   → ERROR / CHARGING 진입
          ├─ events/action_result.rs  → PICKUP_FAILED / PATH_BLOCKED
          └─ events/mission_done.rs   → 마지막 노드 완료 → DB 기록
                                           └─ 다음 PENDING 주문 → 미션 재발급?

[웹 클라이언트]
    │  POST /api/orders
    ▼
web/handlers/orders.rs
    ├─ DB: orders + order_lines INSERT
    ├─ state/cart.rs  → IDLE 카트 선택
    ├─ sender/mission_builder.rs → 미션 노드 조립
    ├─ DB: missions + mission_nodes INSERT
    └─ service.rs::CommandSender → MissionCommand 전송 → [로봇 카트]
```

---

## 구현 순서 및 체크리스트

> 순서 기준: **데이터가 흐르는 방향 역순으로 아래서부터 쌓는다.**
> 각 단계는 이전 단계가 완료된 상태를 전제로 한다.

---

### Phase 1 — 공유 상태 (State Layer)
*가장 먼저 구현. receiver / sender / web 모두 여기를 참조한다.*

- [x] **`state/cart.rs`** — CartStateCache 메서드 구현
  - [x] `update(cart_id, &CartStatus)` — 최신 상태로 덮어쓰기
  - [x] `has_state_changed(cart_id, new_state) -> bool` — 상태 전환 감지
  - [x] `has_node_changed(cart_id, new_node_id) -> bool` — 노드 진행 감지
  - [x] `get_idle_carts() -> Vec<i32>` — IDLE 카트 목록 반환 (미션 배정용)
  - [x] **테스트** (`tests/state_cart.rs`, DB 없음) — 17개 테스트 전체 통과
    - [x] update 4개, has_state_changed 4개, has_node_changed 5개, get_idle_carts 4개

- [x] **`state/mission_ops.rs`** — 이미 뼈대 있음, 필요시 보완
  - [x] `register`, `complete`, `abort` 동작 검증
  - [x] `advance_node` 경계 조건 확인 (마지막 노드 초과 방지)
  - [x] **테스트** (`tests/state_mission.rs`, DB 없음) — 11개 테스트 전체 통과
    - [x] `test_register_and_get_by_cart` — 등록 후 cart_id로 조회
    - [x] `test_advance_node_stops_at_last` — 마지막 노드에서 false 반환
    - [x] `test_complete_removes_from_both_maps` — by_mission, by_cart 모두 제거 확인
    - [x] `test_abort_same_as_complete` — abort 후 조회 시 None

---

### Phase 2 — gRPC 수신 루프 (Receiver)
*로봇에서 CartStatus가 들어오는 진입점. State Layer가 있어야 동작한다.*

- [ ] **`receiver/handler.rs`** — FleetState 주입 후 상태 업데이트 연결
  - [x] `FmsService`에서 `FleetState`를 받아 `handler::run()`에 전달
  - [x] 루프 내 `cart_state_cache.update(status)` 호출 (10Hz, 메모리만)
  - [x] 루프 내 `web_state.cart_tx.send(status)` 호출 (WebSocket 브로드캐스트)
  - [x] DB INSERT는 하지 않음 — 이벤트 감지는 events/ 모듈에 위임
  - [x] **테스트** (`tests/receiver_handler.rs`, DB 없음) — 4개 테스트 전체 통과
    - [x] `test_handler_broadcasts_cart_status` — `broadcast::channel` 구독 후 status 수신 확인
    - [x] `test_handler_broadcasts_multiple_statuses` — 순서대로 3개 수신 확인
    - [x] `test_handler_updates_cart_cache` — CartStateCache 업데이트 확인
    - [x] `test_handler_skips_stream_errors` — 스트림 에러 시 루프 탈출 확인

- [ ] **`receiver/events/state_change.rs`** — 상태 전환 감지 + 이벤트 로그
  - [ ] 이전 상태(CartStateCache) vs 현재 상태 비교
  - [ ] 상태가 바뀐 경우에만 `cart_status_log` INSERT (`event_type = 'STATE_CHANGE'`)
  - [ ] `CART_STATE_ERROR` 진입 → 추가로 알림 생성
  - [ ] 동일 상태 반복 수신 시 INSERT 안 함 (10Hz 중복 방지)
  - [ ] **테스트** (`#[sqlx::test]`, DB 필요)
    - [ ] `test_state_change_inserts_log` — 상태 전환 시 cart_status_log(STATE_CHANGE) 생성 확인
    - [ ] `test_same_state_no_log_insert` — 동일 상태 반복 수신 시 INSERT 안 함 확인

- [ ] **`receiver/events/action_result.rs`** — 액션 결과 처리
  - [ ] `last_action_result == RESULT_PICKUP_FAILED` 감지
    - [ ] `cart_status_log` INSERT (`event_type = 'ACTION_RESULT'`)
    - [ ] 휴먼 에러 구역 미션 생성 여부 판단 (일단 로그만 해도 OK)
  - [ ] `last_action_result == RESULT_PATH_BLOCKED` 감지
    - [ ] `cart_status_log` INSERT (`event_type = 'ACTION_RESULT'`)
  - [ ] **테스트** (`#[sqlx::test]`, DB 필요)
    - [ ] `test_pickup_failed_inserts_log` — PICKUP_FAILED 시 cart_status_log(ACTION_RESULT) 생성 확인
    - [ ] `test_path_blocked_inserts_log` — PATH_BLOCKED 시 cart_status_log(ACTION_RESULT) 생성 확인
    - [ ] `test_success_result_no_log` — RESULT_SUCCESS 시 cart_status_log 미생성 확인

- [ ] **`receiver/events/mission_done.rs`** — 미션 완료 처리
  - [ ] 현재 노드가 마지막 노드(ACTION_CHARGE)이고 result == RESULT_SUCCESS 감지
  - [ ] `missions.status = 'COMPLETED'`, `completed_at = NOW()` UPDATE
  - [ ] `carts.current_mission_id = NULL` UPDATE
  - [ ] `cart_status_log` INSERT (`event_type = 'MISSION_COMPLETE'`)
  - [ ] `ActiveMissionMap.complete(mission_id)` 호출 → 메모리에서 경로 제거
  - [ ] PENDING 주문이 있으면 새 미션 배정 트리거 (Phase 4 완료 후 연결)
  - [ ] **테스트** (`#[sqlx::test]`, fixtures 필요)
    - [ ] `test_mission_done_updates_status_to_completed` — missions.status = 'COMPLETED' 확인
    - [ ] `test_mission_done_clears_cart_mission_id` — carts.current_mission_id = NULL 확인
    - [ ] `test_mission_done_inserts_event_log` — cart_status_log(MISSION_COMPLETE) 생성 확인
    - [ ] `test_non_last_node_does_not_complete` — 중간 노드 도착 시 미션 유지 확인

---

### Phase 3 — 명령 발송 (Sender)
*receiver가 미션 완료를 감지한 뒤, 또는 웹에서 주문이 오면 여기서 미션을 만든다.*

- [ ] **`sender/mission_builder.rs`** — 주문 → MissionCommand 조립
  - [ ] 함수 시그니처 확정: `build_mission(pool, cart_id, order_id) -> Option<MissionCommand>`
  - [ ] `order_lines` 조회 → 피킹 대상 item_id 목록 추출
  - [ ] `totes` 조회 → quantity > 0 인 Tote 선택 (shelf_slot_waypoints ROS2 좌표 포함)
  - [ ] `map_zones` 조회 → DROPOFF 좌표, CHARGE(home_zone_id) 좌표
  - [ ] 노드 순서 조립: `PICKUP(× N) → DROPOFF → CHARGE`
  - [ ] `missions` + `mission_nodes` DB INSERT
  - [ ] `MissionCommand` 반환
  - [ ] **테스트** (`#[sqlx::test]`, fixtures: items/totes/zones/order)
    - [ ] `test_build_mission_node_sequence` — 노드 순서 PICKUP→DROPOFF→CHARGE 확인
    - [ ] `test_build_mission_inserts_to_db` — missions + mission_nodes 레코드 생성 확인
    - [ ] `test_build_mission_none_when_no_stock` — 재고 0 시 None 반환
    - [ ] `test_build_mission_none_when_no_idle_cart` — 존재하지 않는 cart_id 입력 시 처리

- [ ] **`service.rs`** — `CommandSender` 를 외부에서 주입 가능하도록
  - [ ] `web/handlers/orders.rs`에서도 미션을 발급할 수 있도록 공유 채널 설계
  - [ ] 방법: `Arc<Mutex<mpsc::Sender<...>>>` 또는 `tokio::sync::mpsc` 브로드캐스트
  - [ ] **테스트** (`#[tokio::test]`, 인메모리 gRPC)
    - [ ] `test_control_stream_accepts_connection` — 카트 연결 후 스트림 정상 수립 확인

---

### Phase 4 — 웹 레이어 (Web Layer)
*대시보드와 주문 수신. Sender가 있어야 미션 발급까지 완성된다.*

- [ ] **`web/ws.rs`** — WebSocket 핸들러 구현
  - [ ] axum WebSocket upgrade 처리
  - [ ] `WebState.cart_tx.subscribe()` → 수신 루프
  - [ ] CartStatus JSON 직렬화 → 클라이언트 전송
  - [ ] 연결 해제 시 루프 종료
  - [ ] **테스트** (`#[tokio::test]`, axum TestServer)
    - [ ] `test_ws_receives_broadcast` — broadcast 후 WebSocket 클라이언트에 메시지 도달 확인
    - [ ] `test_ws_disconnect_does_not_panic` — 클라이언트 끊김 시 서버 panic 없음 확인

- [ ] **`web/handlers/sessions.rs`** — 세션 관리
  - [ ] `POST /api/sessions` → `simulation_sessions` INSERT, session_id 반환
  - [ ] `PATCH /api/sessions/{id}` → `status = 'COMPLETED'`, `finished_at`, `result_summary`
  - [ ] `GET /api/sessions` → 목록 조회
  - [ ] `GET /api/sessions/{id}/result` → 상세 집계
  - [ ] `GET /api/sessions/compare` → 세션 간 지표 비교
  - [ ] **테스트** (`#[sqlx::test]`, axum TestServer)
    - [ ] `test_create_session_returns_id` — POST 후 201 + session_id JSON 응답 확인
    - [ ] `test_finish_session_updates_status` — PATCH 후 DB status = 'COMPLETED' 확인
    - [ ] `test_list_sessions_empty` — 세션 없을 때 빈 배열 반환
    - [ ] `test_finish_nonexistent_session_returns_404`

- [ ] **`web/handlers/orders.rs`** — 주문 수신 + 미션 발급
  - [ ] 요청 바디 파싱 (order_number, priority, lines: [{item_id, quantity}])
  - [ ] `orders` + `order_lines` INSERT
  - [ ] 재고 확인 (totes.quantity >= 요청 수량)
  - [ ] IDLE 카트 선택 (`CartStateCache.get_idle_carts()`)
  - [ ] `mission_builder::build_mission()` 호출
  - [ ] `CommandSender`로 MissionCommand 전송
  - [ ] **테스트** (`#[sqlx::test]`, axum TestServer, fixtures: items/totes/carts)
    - [ ] `test_post_order_creates_mission` — 201 응답 + missions 레코드 생성 확인
    - [ ] `test_post_order_no_stock_returns_409` — 재고 부족 시 409 반환
    - [ ] `test_post_order_no_idle_cart_returns_503` — IDLE 카트 없을 때 503 반환
    - [ ] `test_post_order_duplicate_order_number_returns_409` — 중복 주문번호 거부

- [ ] **`web/handlers/dashboard.rs`** — 집계 조회
  - [ ] `GET /api/dashboard/orders` → 상태별 주문 수
  - [ ] `GET /api/dashboard/missions` → 상태별 미션 수
  - [ ] `GET /api/dashboard/carts` → 카트별 현재 상태 (CartStateCache 또는 DB)
  - [ ] `GET /api/dashboard/inventory` → 재고 현황 집계
  - [ ] **테스트** (`#[sqlx::test]`, axum TestServer)
    - [ ] `test_dashboard_orders_counts_by_status` — PENDING 2개 / FULFILLED 1개 fixture 후 집계 확인
    - [ ] `test_dashboard_carts_reflects_cache` — CartStateCache 값이 응답에 반영 확인

- [ ] **`web/routes.rs`** — axum Router 조립
  - [ ] 모든 핸들러 등록
  - [ ] `Extension(pool)`, `Extension(fleet_state)`, `Extension(web_state)` 주입
  - [ ] **테스트** (라우팅 연결 확인, DB 불필요)
    - [ ] `test_unknown_route_returns_404` — 미등록 경로 404 확인

---

### Phase 5 — 통합 + 서버 기동
*모든 레이어를 main.rs에서 조립한다.*

- [ ] **`main.rs`** — 전체 조립
  - [ ] `FleetState::new()` 생성
  - [ ] `WebState::new()` 생성
  - [ ] `FmsService { pool, fleet, web }` 에 모두 주입
  - [ ] gRPC 서버 + axum 웹 서버를 `tokio::join!`으로 동시 실행

- [ ] **`service.rs`** — FmsService 필드 확정
  - [ ] `pool: PgPool`
  - [ ] `fleet: FleetState`
  - [ ] `web: WebState`

---

### Phase 6 — 검증
- [ ] `docker-compose up` → DB 기동 확인
- [ ] `cargo run` → 서버 기동 확인 (DB 연결 성공 로그)
- [ ] **`cargo test --lib`** → 단위 테스트 전체 통과 확인 (DB 불필요)
- [ ] **`DATABASE_URL=... cargo test`** → DB 통합 테스트 전체 통과 확인
- [ ] gRPC 클라이언트 (grpcurl 또는 ROS2 시뮬레이터) 연결 테스트
- [ ] `POST /api/orders` → 미션 생성 + 카트에 MissionCommand 전달 확인
- [ ] WebSocket 연결 → CartStatus 실시간 수신 확인

---

---

## 테스트 전략

### 테스트 종류 분류

| 종류 | 도구 | 대상 | 특징 |
|---|---|---|---|
| **단위 테스트** | `#[test]` (표준) | State Layer | DB 없음, 순수 로직만 |
| **DB 통합 테스트** | `#[sqlx::test]` | Receiver events, mission_builder | 실제 DB, 테스트마다 트랜잭션 롤백 |
| **HTTP 테스트** | `axum::test` | Web handlers | 실제 라우터, 인메모리 |
| **gRPC 통합 테스트** | `tonic` 내장 | service.rs | 실제 gRPC 스트림 |
| **E2E 검증** | `docker-compose` + curl/grpcurl | 전체 시스템 | Phase 6 |

> **원칙**: DB가 필요 없는 로직은 반드시 단위 테스트로 먼저 잡는다.
> `#[sqlx::test]`는 각 테스트가 끝나면 자동 롤백되어 DB를 오염시키지 않는다.

---

### Phase 1 테스트 — State Layer (단위 테스트)

DB 없음. `state/cart.rs` 하단에 `#[cfg(test)]` 블록으로 작성.

```rust
// state/cart.rs 하단

#[cfg(test)]
mod tests {
    use super::*;

    fn make_status(cart_id: i32, state: i32, node_id: &str) -> CachedCartState {
        CachedCartState {
            x: 0.0, y: 0.0, yaw: 0.0,
            state,
            battery_level: 80.0,
            current_mission_id: "M-001".into(),
            last_processed_node_id: node_id.into(),
            last_action_result: 0,
        }
    }

    #[test]
    fn test_has_state_changed_detects_transition() {
        let mut cache = CartStateCache::new();
        cache.update(1, make_status(1, 0 /*IDLE*/, ""));

        // IDLE → MOVING 으로 바뀌면 true
        assert!(cache.has_state_changed(1, 1 /*MOVING*/));
        // 같은 상태면 false
        assert!(!cache.has_state_changed(1, 0 /*IDLE*/));
    }

    #[test]
    fn test_get_idle_carts_returns_only_idle() {
        let mut cache = CartStateCache::new();
        cache.update(1, make_status(1, 0 /*IDLE*/, ""));
        cache.update(2, make_status(2, 1 /*MOVING*/, "N-001"));
        cache.update(3, make_status(3, 0 /*IDLE*/, ""));

        let idle = cache.get_idle_carts();
        assert_eq!(idle.len(), 2);
        assert!(idle.contains(&1));
        assert!(idle.contains(&3));
    }
}
```

`state/mission_ops.rs` 단위 테스트:

```rust
// state/mission_ops.rs 하단

#[cfg(test)]
mod tests {
    use super::*;
    use crate::state::mission::{ActiveMission, ActiveNode};

    fn dummy_mission(mission_id: &str, cart_id: i32, node_count: usize) -> ActiveMission {
        ActiveMission {
            mission_id: mission_id.into(),
            cart_id,
            order_id: Some(1),
            current_node_index: 0,
            nodes: (0..node_count).map(|i| ActiveNode {
                node_id: format!("N-{:03}", i),
                target_x: 0.0, target_y: 0.0,
                action: 0,
                target_item: None,
                target_quantity: 1,
                target_floor: 1,
            }).collect(),
        }
    }

    #[test]
    fn test_register_and_get_by_cart() {
        let mut map = ActiveMissionMap::new();
        map.register(dummy_mission("M-001", 7, 3));

        let m = map.get_by_cart(7).unwrap();
        assert_eq!(m.mission_id, "M-001");
        assert_eq!(m.current_node_index, 0);
    }

    #[test]
    fn test_advance_node_stops_at_last() {
        let mut map = ActiveMissionMap::new();
        map.register(dummy_mission("M-002", 3, 2)); // 노드 2개

        assert!(map.advance_node("M-002"));  // 0 → 1 성공
        assert!(!map.advance_node("M-002")); // 마지막, 더 이상 못 감
    }

    #[test]
    fn test_complete_removes_from_both_maps() {
        let mut map = ActiveMissionMap::new();
        map.register(dummy_mission("M-003", 5, 1));

        let removed = map.complete("M-003");
        assert!(removed.is_some());
        assert!(map.get_by_cart(5).is_none());
        assert!(map.by_mission.get("M-003").is_none());
    }
}
```

---

### Phase 2 테스트 — Receiver Events (DB 통합 테스트)

`Cargo.toml`에 `[dev-dependencies]` 추가 필요:

```toml
[dev-dependencies]
sqlx = { version = "0.8", features = ["runtime-tokio", "postgres", "macros"] }
tokio = { version = "1", features = ["full"] }
```

`#[sqlx::test]`는 테스트 DB를 자동 생성하고 테스트 후 자동 롤백한다.
`DATABASE_URL` 환경변수가 필요하므로 `.env` 파일 또는 `export`로 설정.

```rust
// receiver/events/state_change.rs 하단

#[cfg(test)]
mod tests {
    use super::*;
    use sqlx::PgPool;

    // 테스트용 CartStatus 생성 헬퍼
    fn cart_status_error(cart_id: i32) -> crate::proto::fms_v1::CartStatus {
        crate::proto::fms_v1::CartStatus {
            cart_id,
            state: 5, // CART_STATE_ERROR
            x: 1.0, y: 2.0, yaw: 0.0,
            battery_level: 30.0,
            current_mission_id: "M-001".into(),
            last_node_id: "N-003".into(),
            last_action_result: 0,
            timestamp: None,
        }
    }

    #[sqlx::test]
    async fn test_error_state_creates_alert(pool: PgPool) {
        let status = cart_status_error(1);

        // 에러 상태 처리 호출
        handle_state_change(&pool, &status).await;

        // alerts 테이블에 기록됐는지 확인
        let count: i64 = sqlx::query_scalar(
            "SELECT COUNT(*) FROM alerts WHERE cart_id = $1 AND alert_type = 'CART_ERROR'"
        )
        .bind(1_i32)
        .fetch_one(&pool)
        .await
        .unwrap();

        assert_eq!(count, 1);
    }
}
```

```rust
// receiver/events/mission_done.rs 하단

#[cfg(test)]
mod tests {
    use super::*;
    use sqlx::PgPool;

    #[sqlx::test(fixtures("mission_fixture"))]
    async fn test_mission_done_updates_db(pool: PgPool) {
        // fixtures/mission_fixture.sql 로 테스트 데이터 삽입 (session, cart, mission, nodes)
        let status = make_charge_complete_status(/* cart_id=1, mission_id="M-TEST" */);

        handle_mission_done(&pool, &status).await;

        let mission_status: String = sqlx::query_scalar(
            "SELECT status FROM missions WHERE mission_id = 'M-TEST'"
        )
        .fetch_one(&pool)
        .await
        .unwrap();

        assert_eq!(mission_status, "COMPLETED");
    }
}
```

---

### Phase 3 테스트 — mission_builder (DB 통합 테스트)

미션 빌더는 여러 테이블을 조회하므로 fixture 기반 테스트가 필요하다.

```rust
// sender/mission_builder.rs 하단

#[cfg(test)]
mod tests {
    use super::*;
    use sqlx::PgPool;

    #[sqlx::test(fixtures("seed_items", "seed_totes", "seed_zones", "seed_order"))]
    async fn test_build_mission_returns_correct_node_sequence(pool: PgPool) {
        // fixture: cart_id=1, order_id=1 (A001 상품 2개 주문)
        let cmd = build_mission(&pool, 1, 1).await.unwrap();

        // 노드 순서: PICKUP → PICKUP → DROPOFF → CHARGE
        let nodes = &cmd.nodes;
        assert_eq!(nodes[0].action, ActionType::ActionPickup as i32);
        assert_eq!(nodes[1].action, ActionType::ActionPickup as i32);
        assert_eq!(nodes[2].action, ActionType::ActionDropoff as i32);
        assert_eq!(nodes[3].action, ActionType::ActionCharge as i32);
    }

    #[sqlx::test(fixtures("seed_totes_empty", "seed_order"))]
    async fn test_build_mission_returns_none_when_no_stock(pool: PgPool) {
        // 재고가 0인 경우 None 반환
        let result = build_mission(&pool, 1, 1).await;
        assert!(result.is_none());
    }
}
```

---

### Phase 4 테스트 — Web Handlers (HTTP 테스트)

axum의 `TestClient` 또는 `tower::ServiceExt`를 사용.

```toml
[dev-dependencies]
axum-test = "0.14"   # 또는 tower, hyper 직접 사용
serde_json = "1"
```

```rust
// web/handlers/orders.rs 하단

#[cfg(test)]
mod tests {
    use axum_test::TestServer;
    use serde_json::json;

    #[sqlx::test(fixtures("seed_items", "seed_carts_idle"))]
    async fn test_post_order_creates_mission(pool: sqlx::PgPool) {
        let app = crate::web::build_router(pool.clone());
        let server = TestServer::new(app).unwrap();

        let res = server.post("/api/orders")
            .json(&json!({
                "session_id": 1,
                "order_number": "ORD-20260316-0001",
                "priority": 0,
                "lines": [{ "item_id": 1, "quantity": 2 }]
            }))
            .await;

        assert_eq!(res.status_code(), 201);

        // DB에 orders 레코드 생성 확인
        let count: i64 = sqlx::query_scalar(
            "SELECT COUNT(*) FROM orders WHERE order_number = 'ORD-20260316-0001'"
        )
        .fetch_one(&pool).await.unwrap();
        assert_eq!(count, 1);
    }

    #[sqlx::test(fixtures("seed_items", "seed_carts_all_busy"))]
    async fn test_post_order_returns_503_when_no_idle_carts(pool: sqlx::PgPool) {
        let app = crate::web::build_router(pool);
        let server = TestServer::new(app).unwrap();

        let res = server.post("/api/orders")
            .json(&json!({
                "session_id": 1,
                "order_number": "ORD-20260316-0002",
                "priority": 0,
                "lines": [{ "item_id": 1, "quantity": 1 }]
            }))
            .await;

        // IDLE 카트 없으면 503 또는 202(큐 대기) 반환
        assert!(res.status_code() == 503 || res.status_code() == 202);
    }
}
```

---

### Phase 5 테스트 — gRPC 통합 테스트

tonic은 실제 서버를 인메모리로 띄울 수 있다.

```rust
// tests/grpc_integration.rs  (server/tests/ 폴더)

use tonic::transport::Channel;
use fms_server::proto::fms_v1::{
    fleet_management_client::FleetManagementClient,
    CartStatus,
};
use tokio_stream::iter;

#[tokio::test]
async fn test_control_stream_receives_mission_command() {
    // 인메모리 서버 기동
    let addr = "127.0.0.1:0"; // 포트 자동 배정
    // ... 서버 spawn ...

    let mut client = FleetManagementClient::connect(addr).await.unwrap();

    let statuses = vec![
        CartStatus { cart_id: 1, state: 0, battery_level: 80.0, ..Default::default() },
    ];

    let response = client.control_stream(iter(statuses)).await.unwrap();
    let mut stream = response.into_inner();

    // 첫 응답이 올 때까지 대기 (타임아웃 설정 권장)
    // 현재 stub 상태라 None이 맞음
    let msg = tokio::time::timeout(
        std::time::Duration::from_millis(200),
        stream.message()
    ).await;

    // 미션 빌더 구현 후에는 Some(MissionCommand) 검증으로 교체
    assert!(msg.is_err() || matches!(msg, Ok(Ok(None))));
}
```

---

### 테스트 실행 명령

```bash
# 단위 테스트만 (DB 불필요)
cargo test --lib

# DB 통합 테스트 포함 (docker-compose up db 선행 필요)
DATABASE_URL=postgres://fms:***REDACTED***@localhost:5432/fms cargo test

# 특정 모듈만
cargo test state::

# 특정 테스트 함수만
cargo test test_advance_node_stops_at_last

# 로그 출력 포함
cargo test -- --nocapture
```

---

## 파일-단계 매핑 요약

| 파일 | Phase | 현재 상태 |
|---|---|---|
| `state/cart.rs` | 1 | 구조체만, 메서드 없음 |
| `state/mission_ops.rs` | 1 | 뼈대 구현 완료 |
| `receiver/handler.rs` | 2 | FleetState 연결 필요 |
| `receiver/events/state_change.rs` | 2 | stub |
| `receiver/events/action_result.rs` | 2 | stub |
| `receiver/events/mission_done.rs` | 2 | stub |
| `sender/mission_builder.rs` | 3 | stub |
| `service.rs` | 3, 5 | pool만 주입됨 |
| `web/ws.rs` | 4 | stub |
| `web/handlers/sessions.rs` | 4 | stub |
| `web/handlers/orders.rs` | 4 | stub |
| `web/handlers/dashboard.rs` | 4 | stub |
| `web/routes.rs` | 4 | stub |
| `main.rs` | 5 | pool만 연결됨 |
