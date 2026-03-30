# FMS 서버 구현 순서

## 전체 데이터 흐름 (완성 후 기준)

```
[Python 시뮬레이션 스크립트]  ──DB INSERT──→  [PostgreSQL]  ──pg_notify──→  [FMS 서버]
    │                                                                           │
    ├─ 세션 생성 (params JSONB)     →  new_session 알림   →  session_id 갱신    │
    ├─ 주문 생성 (설정된 속도)      →  new_order 알림     →  미션 발급 시도     │
    ├─ 완료 대기 (polling)                                                      │
    └─ 세션 종료 UPDATE             →  end_session 알림   →  이벤트 flush       │
                                                                                │
[로봇 카트]  ◄──── gRPC bidirectional stream ────►  [FMS 서버]                  │
    │  CartStatus 송신                              MissionCommand 수신          │
    ▼                                                                           ▼
receiver/handler.rs::CartStatusHandler::run()
    ├─ process_status()        → 이벤트 감지 (이전 캐시 vs 현재 상태)
    │    ├─ state_change.rs    → 상태 전환 → 이벤트 버퍼 push
    │    │                       + IDLE 전환 시 PENDING 주문 재시도 트리거
    │    ├─ action_result.rs   → PICKUP_FAILED, PATH_BLOCKED → 이벤트 버퍼 push
    │    └─ mission_done.rs    → 마지막 노드 완료 → missions DB UPDATE + 이벤트 push
    ├─ cart_state_cache.update()  → 메모리 캐시 갱신
    └─ web_state.cart_tx.send()  → WebSocket 브로드캐스트

[미션 발급 트리거 — FMS 서버 내부]
    pg_notify('new_order')    →  scheduler: IDLE+배터리 충분 카트 선택
    IDLE 전환 감지             →  scheduler: PENDING 주문 재시도
        ├─ build_mission(pool, fms, cart_id, order_id)
        └─ CommandRouter.send_to_cart() → [로봇 카트]
```

---

## 설계 원칙

### DB 쓰기 전략
- **이벤트 로그** (`cart_status_log`): 메모리 버퍼에 축적, 서버 종료 시 일괄 INSERT
- **미션 상태** (`missions`): 즉시 UPDATE (주문 추적/대시보드에 필요)
- **주문/미션 생성** (`orders`, `missions`, `mission_nodes`): 즉시 INSERT
- **실시간 위치**: CartStateCache (메모리) + WebSocket 브로드캐스트만

### 세션 관리 — Python 스크립트가 주도
- FMS 서버는 세션을 직접 생성/종료하지 않음 (상시 대기 서비스)
- Python 시뮬레이션 스크립트가 DB에 직접 세션 생성/종료
- pg_notify로 FMS 서버에 세션 시작/종료 알림
- FMS 서버는 알림을 받아 session_id 갱신 / 이벤트 flush 수행

세션 경계:
- 시작: Python 스크립트가 `simulation_sessions INSERT` + `pg_notify('new_session')`
- 종료: 모든 주문 처리 완료 확인 후 `UPDATE COMPLETED` + `pg_notify('end_session')`

### handler.rs 실행 순서
```
1. process_status()   — 이전 캐시 상태와 비교 (변화 감지)
2. cache.update()     — 캐시를 최신 상태로 갱신
3. cart_tx.send()     — WebSocket 브로드캐스트
```
반드시 process → update 순서. update가 먼저 오면 has_state_changed()가 항상 false.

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

- [x] **`state/event_log.rs`** — 이벤트 로그 구조체
  - [x] `CartEventLog` 구조체 (cart_id, event_type, x, y, state, ...)
  - [x] `EventType` enum (StateChange, NodeArrived, ActionResult, MissionComplete, MissionAbort)

- [x] **`state/flush.rs`** — 세션 시작/종료 + bulk INSERT
  - [x] `start_session(pool, fleet, name)` → simulation_sessions INSERT, session_id 저장
  - [x] `finish_session(pool, fleet)` → 이벤트 drain → cart_status_log bulk INSERT → 세션 COMPLETED
  - [x] **테스트** (`tests/flush.rs`, DB 필요) — 4개 테스트 전체 통과
    - [x] `test_start_session_creates_record` — INSERT 후 session_id > 0 확인
    - [x] `test_finish_session_bulk_inserts_events` — 버퍼 3개 → cart_status_log 3건 확인
    - [x] `test_finish_session_marks_completed` — 세션 status = 'COMPLETED' + finished_at 확인
    - [x] `test_finish_session_empty_buffer_no_error` — 이벤트 0건이어도 에러 안 남

- [x] **`state/mod.rs`** — FleetState 공유 상태
  - [x] `carts: Arc<RwLock<CartStateCache>>`
  - [x] `missions: Arc<RwLock<ActiveMissionMap>>`
  - [x] `event_buffer: Arc<RwLock<Vec<CartEventLog>>>` — 이벤트 메모리 버퍼
  - [x] `session_id: Arc<AtomicI32>` — 현재 세션 ID (0 = 없음)
  - [x] `push_event()`, `drain_events()` 헬퍼 메서드

---

### Phase 2 — gRPC 수신 루프 (Receiver)
*로봇에서 CartStatus가 들어오는 진입점. State Layer가 있어야 동작한다.*

- [x] **`receiver/handler.rs`** — FleetState 주입 후 상태 업데이트 연결
  - [x] `FmsService`에서 `FleetState` + `WebState`를 받아 `handler::run()`에 전달
  - [x] 루프 순서: process_status() → cache.update() → cart_tx.send()
  - [x] DB INSERT는 하지 않음 — 이벤트 감지는 events/ 모듈에 위임
  - [x] 제네릭 Stream 파라미터로 테스트 주입 가능
  - [x] **테스트** (`tests/receiver_handler.rs`, DB 없음) — 4개 테스트 전체 통과
    - [x] `test_handler_broadcasts_cart_status` — broadcast 수신 확인
    - [x] `test_handler_broadcasts_multiple_statuses` — 순서대로 3개 수신 확인
    - [x] `test_handler_updates_cart_cache` — CartStateCache 업데이트 확인
    - [x] `test_handler_skips_stream_errors` — 스트림 에러 시 루프 탈출 확인

- [x] **`receiver/events/state_change.rs`** — 상태 전환 감지 + 이벤트 버퍼 push
  - [x] 이전 상태(CartStateCache) vs 현재 상태 비교 (`has_state_changed()`)
  - [x] 상태가 바뀐 경우에만 이벤트 버퍼에 push (`EventType::StateChange`)
  - [x] 동일 상태 반복 수신 시 push 안 함 (10Hz 중복 방지)
  - [x] DB INSERT 제거 → 메모리 버퍼 방식으로 변경
  - [x] `CART_STATE_ERROR` 진입 → 이벤트 버퍼 push + WebSocket 브로드캐스트로 처리 (별도 알림 테이블 불필요)
  - [x] **테스트** (`tests/state_change.rs`, DB 불필요) — 4개 테스트 전체 통과
    - [x] `test_state_change_first_status_pushes_event` — 첫 수신 시 이벤트 push 확인
    - [x] `test_state_change_pushes_event` — IDLE→MOVING 전환 시 이벤트 push 확인
    - [x] `test_same_state_no_push` — 동일 상태 반복 시 버퍼 비어있음 확인
    - [x] `test_consecutive_state_changes_push_multiple` — 연속 전환 시 이벤트 2건 확인

- [x] **`receiver/events/action_result.rs`** — 액션 결과 처리
  - [x] `last_action_result == RESULT_PICKUP_FAILED` 감지 → 이벤트 버퍼 push
  - [x] `last_action_result == RESULT_PATH_BLOCKED` 감지 → 이벤트 버퍼 push
  - [x] SUCCESS / UNKNOWN은 무시, 동일 결과 반복 수신 시 중복 방지
  - [x] **테스트** (`tests/action_result.rs`, DB 불필요) — 6개 테스트 전체 통과
    - [x] `test_pickup_failed_pushes_event` — PICKUP_FAILED 시 이벤트 버퍼 push 확인
    - [x] `test_path_blocked_pushes_event` — PATH_BLOCKED 시 이벤트 버퍼 push 확인
    - [x] `test_failed_generic_pushes_event` — FAILED_GENERIC 시 이벤트 버퍼 push 확인
    - [x] `test_success_result_no_push` — RESULT_SUCCESS 시 버퍼 비어있음 확인
    - [x] `test_unknown_result_no_push` — RESULT_UNKNOWN 시 버퍼 비어있음 확인
    - [x] `test_same_result_no_duplicate_push` — 동일 결과 반복 시 중복 방지 확인

- [x] **`receiver/events/mission_done.rs`** — 미션 완료 처리
  - [x] 마지막 노드 + RESULT_SUCCESS 감지 → 미션 완료
  - [x] `missions.status = 'COMPLETED'`, `completed_at = NOW()` DB 즉시 UPDATE
  - [x] 이벤트 버퍼 push (`EventType::MissionComplete`)
  - [x] `ActiveMissionMap.complete(mission_id)` 호출 → 메모리에서 제거
  - [x] **테스트** (`tests/mission_done.rs`, DB 불필요) — 6개 테스트 전체 통과
    - [x] `test_last_node_success_completes_mission` — 마지막 노드 SUCCESS → 이벤트 push + 맵 제거
    - [x] `test_middle_node_success_no_completion` — 중간 노드 SUCCESS → 미션 유지
    - [x] `test_last_node_failed_no_completion` — 마지막 노드 FAILED → 미션 유지
    - [x] `test_no_active_mission_ignored` — 활성 미션 없는 카트 → 무시
    - [x] `test_unknown_result_ignored` — RESULT_UNKNOWN → 무시
    - [x] `test_empty_node_id_ignored` — 빈 node_id → 무시

---

### Phase 3 — 명령 발송 (Sender)
*receiver가 미션 완료를 감지한 뒤, 또는 웹에서 주문이 오면 여기서 미션을 만든다.*

- [x] **`sender/mission/builder.rs`** — 주문 → MissionCommand 조립
  - [x] 함수 시그니처: `build_mission(pool, fms, cart_id, order_id) -> Option<MissionCommand>`
  - [x] `order_query.rs` — order_lines PENDING 라인 조회
  - [x] `tote_query.rs` — totes + shelf_slot_waypoints 조인 → 피킹 대상 Tote 선택
  - [x] `zone_query.rs` — map_zones DROPOFF/CHARGE 좌표 조회 (`tokio::join!` 병렬)
  - [x] `node_builder.rs` — PICKUP/DROPOFF/CHARGE MissionNode 생성
  - [x] `mission_query.rs` — missions + mission_nodes 트랜잭션 INSERT (실패 시 롤백)
  - [x] `MissionCommand` 반환 (DB 실패 시 None)
  - [ ] **테스트** (DB 필요 — Phase 6에서 통합 검증)

- [x] **`sender/command.rs`** — `CommandRouter` (cart-ID 기반 채널 레지스트리)
  - [x] `register(cart_id, tx)` / `unregister(cart_id)` — 카트 연결/해제
  - [x] `send_to_cart(cart_id, cmd) -> bool` — 특정 카트에 MissionCommand 전송
  - [x] `connected_carts() -> Vec<i32>` — 현재 연결된 카트 목록
  - [x] **테스트** (`tests/command_router.rs`, DB 없음) — 5개 테스트 전체 통과

- [x] **`sender/estop.rs`** — 긴급 정지/재개 명령
  - [x] `send_estop(cart_id)` / `send_resume(cart_id)` — CommandRouter 활용

- [x] **`service.rs`** — CommandRouter 주입
  - [x] `FmsService`에 `router: CommandRouter` 필드 추가
  - [x] `handler.rs`에서 `router` 받아 첫 메시지 시 register, 스트림 종료 시 unregister
  - [x] web에서도 `CommandRouter.send_to_cart()`로 미션 발급 가능

- [x] **`sender/mission/node_builder.rs`** — 테스트
  - [x] **테스트** (`tests/node_builder.rs`, DB 없음) — 5개 테스트 전체 통과

---

### Phase 4 — 웹 레이어 (Web Layer)
*대시보드와 주문 수신. Sender가 있어야 미션 발급까지 완성된다.*

- [x] **`web/ws.rs`** — WebSocket 핸들러 구현
  - [x] axum WebSocket upgrade 처리
  - [x] `WebState.cart_tx.subscribe()` → 수신 루프
  - [x] CartStatus JSON 직렬화 → 클라이언트 전송

- [x] **`web/handlers/sessions/`** — 세션 조회 (시작/종료는 서버 라이프사이클)
  - [x] `GET /api/sessions` → 목록 조회
  - [x] `GET /api/sessions/{id}/result` → 상세 집계 (orders/missions/events 병렬 쿼리)
  - [x] `GET /api/sessions/compare?ids=1,2,3` → 세션 간 지표 비교

- [x] **`web/handlers/dashboard/`** — 집계 조회
  - [x] `GET /api/dashboard/orders` → 상태별 주문 수
  - [x] `GET /api/dashboard/missions` → 상태별 미션 수
  - [x] `GET /api/dashboard/carts` → 카트별 현재 상태
  - [x] `GET /api/dashboard/inventory` → 재고 현황 집계

- [x] **`web/routes.rs`** — axum Router 조립 (WebSocket + 세션 + 대시보드 전체 완료)

> **`web/handlers/orders.rs` 제거 — 미션 스케줄러로 대체**
> POST /api/orders 방식 폐기. 외부 스크립트가 DB에 직접 INSERT하는 구조로 변경.
> 미션 발급 트리거는 아래 두 곳에서 담당:
> - pg_notify (`new_order` 채널) — 주문 INSERT 시 즉시 감지
> - 카트 IDLE 전환 시점 — `state_change.rs`에서 감지 후 스케줄러 호출

---

### Phase 4.5 — 미션 스케줄러 (Scheduler)
*주문 감지 → 카트 선택 → 미션 발급. FMS 서버 내부 리스너 + 외부 Python 스크립트로 구성.*

#### A. DB 트리거 (`db/fms.sql`)

- [x] `pg_notify` 트리거 3종 추가:
  - [x] `new_session` — simulation_sessions INSERT 시
  - [x] `new_order` — orders INSERT 시 (payload: order_id)
  - [x] `end_session` — simulation_sessions UPDATE(status='COMPLETED'/'ABORTED') 시

#### B. FMS 서버 리스너 (`scheduler.rs`)

- [x] **PgListener** — 3개 채널 구독, `tokio::spawn`으로 백그라운드 실행
  - [x] `new_session` 수신 → `FmsState.session_id` 갱신
  - [x] `new_order` 수신 → `try_dispatch()` 호출
  - [x] `end_session` 수신 → `flush::finish_session()` 호출 → 이벤트 flush
- [x] **IDLE 전환 트리거** — `handler.rs`에서 IDLE 전환 감지 시 `try_dispatch()` 호출
  → pg_notify를 놓친 PENDING 주문 재시도
- [x] **`try_dispatch()` 미션 발급 로직**:
  1. `SELECT ... FROM orders WHERE session_id=$1 AND status='PENDING' ORDER BY priority DESC, created_at LIMIT 1`
  2. IDLE + 배터리 임계값(20%) 이상 카트 조회 (`CartStateCache::find_dispatchable_cart()`)
  3. 카트 없으면 리턴 (다음 트리거 때 재시도)
  4. `UPDATE orders SET status='PROCESSING'` CAS (중복 발급 방지)
  5. `build_mission(pool, fms, cart_id, order_id)` 호출
  6. `CommandRouter.send_to_cart()` 전송
  7. 실패 시 `rollback_order()` → 주문을 PENDING으로 복원

#### C. Python 시뮬레이션 스크립트 (`scripts/simulate.py`)

- [x] **사전 검증** — DB 연결 + FMS 서버 응답 확인 (실패 시 종료)
- [x] **입력 파라미터** (CLI args 또는 대화형 input):
  - [x] `order_rate` — 분당 주문 수 (기본: 10)
  - [x] `max_items_per_order` — 주문당 최대 품목 수 (기본: 5)
  - [x] `duration_minutes` — 시뮬레이션 시간 (기본: 30)
  - [x] `robot_count` — 참여 카트 수 (기본: 10, params 기록용)
- [x] **세션 생성** — simulation_sessions INSERT (params에 설정값 JSONB 저장)
- [x] **주문 생성 루프** — duration_minutes 동안 설정 속도로 orders + order_lines INSERT
  - [x] item_id는 items 테이블에서 랜덤 선택
  - [x] quantity는 1~3 랜덤, 25% 확률 긴급(priority=1)
- [x] **완료 대기** — 주문 생성 종료 후 PENDING/PROCESSING 주문이 0이 될 때까지 polling
  - [x] 타임아웃 설정 (duration의 2배) — 초과 시 ABORTED
- [x] **세션 종료** — simulation_sessions UPDATE (COMPLETED, finished_at, result_summary JSONB)
- [x] **비정상 종료 처리** (Ctrl+C / 예외) — SIGINT/SIGTERM 핸들러, 세션을 ABORTED로 마킹

---

### Phase 5 — 통합 + 서버 기동

- [x] **`main.rs`** — 전체 조립 (세션 관리 제거, 스케줄러 리스너 추가)
  - [x] `FmsState::new()` + `WebState::new()` + `CommandRouter::new()` 생성
  - [x] `flush::start_session()` 제거 (Python이 담당)
  - [x] `flush::finish_session()` 제거 → `end_session` pg_notify로 대체
  - [x] `tokio::spawn(scheduler::run())` — PgListener 백그라운드 실행
  - [x] `tokio::select!` — gRPC(:8001) + axum(:8080) 동시 실행
  - [x] `Ctrl+C` → graceful shutdown (세션 종료와 무관)

---

### Phase 6 — 검증
- [x] `docker-compose up` → DB 기동 확인
- [x] `cargo run` → FMS 서버 기동 확인 (세션 없이 대기 상태)
  - [x] `localhost` → `127.0.0.1` 변경 (Windows IPv6 resolve 이슈 해결)
- [x] **`cargo test`** → 62개 전체 테스트 통과 확인
- [x] REST API 검증 (curl):
  - [x] `GET /api/sessions` → 200 OK
  - [x] `GET /api/sessions/{id}/result` → 200 OK (세션 상세 + 통계)
  - [x] `GET /api/dashboard/orders` → 200 OK
  - [x] `GET /api/dashboard/missions` → 200 OK
  - [x] `GET /api/dashboard/carts` → 200 OK
  - [x] `GET /api/dashboard/inventory` → 200 OK
- [ ] Unity + ROS2 + gRPC 연결 → CartStatus 수신 확인
- [ ] `python scripts/simulate.py` 실행 → 세션 생성 + 주문 생성 확인
- [ ] pg_notify 수신 → 미션 자동 발급 → 카트에 MissionCommand 전달 확인
- [ ] IDLE 카트 전환 시 PENDING 주문 자동 재시도 확인
- [ ] 시뮬레이션 완료 → 세션 COMPLETED + 이벤트 flush 확인
- [ ] WebSocket 연결 → CartStatus 실시간 수신 확인

---

## 파일-단계 매핑 요약

| 파일 | Phase | 현재 상태 |
|---|---|---|
| `state/cart.rs` | 1 | ✅ 완료 |
| `state/cached_cart.rs` | 1 | ✅ 완료 |
| `state/mission.rs` | 1 | ✅ 완료 |
| `state/mission_ops.rs` | 1 | ✅ 완료 |
| `state/event_log.rs` | 1 | ✅ 완료 |
| `state/flush.rs` | 1 | ✅ 완료 |
| `state/mod.rs` | 1 | ✅ 완료 |
| `receiver/handler.rs` | 2 | ✅ 완료 |
| `receiver/process.rs` | 2 | ✅ 완료 |
| `receiver/events/state_change.rs` | 2 | ✅ 완료 |
| `receiver/events/action_result.rs` | 2 | ✅ 완료 |
| `receiver/events/mission_done.rs` | 2 | ✅ 완료 |
| `sender/mission/builder.rs` | 3 | ✅ 완료 |
| `sender/mission/node_builder.rs` | 3 | ✅ 완료 |
| `sender/mission/order_query.rs` | 3 | ✅ 완료 |
| `sender/mission/tote_query.rs` | 3 | ✅ 완료 |
| `sender/mission/zone_query.rs` | 3 | ✅ 완료 |
| `sender/mission/mission_query.rs` | 3 | ✅ 완료 |
| `sender/command.rs` | 3 | ✅ 완료 |
| `sender/estop.rs` | 3 | ✅ 완료 |
| `service.rs` | 3, 5 | ✅ CommandRouter + FleetState + WebState 주입 완료 |
| `web/ws.rs` | 4 | ✅ 완료 |
| `web/routes.rs` | 4 | ✅ 완료 (WebSocket + 세션 + 대시보드 전체) |
| `web/handlers/sessions/` | 4 | ✅ 완료 (list / result / compare) |
| `web/handlers/dashboard/` | 4 | ✅ 완료 (orders / missions / carts / inventory) |
| `db/fms.sql` | 4.5-A | ✅ 완료 (pg_notify 트리거 3종) |
| `scheduler.rs` | 4.5-B | ✅ 완료 (PgListener + try_dispatch) |
| `receiver/handler.rs` | 4.5-B | ✅ IDLE 전환 시 try_dispatch 호출 추가 완료 |
| `scripts/simulate.py` | 4.5-C | ✅ 완료 (DB/FMS 검증 + 세션 + 주문 + 대기 + 종료) |
| `main.rs` | 5 | ✅ 완료 (gRPC+axum+PgListener 동시 실행, 세션 관리 제거) |
