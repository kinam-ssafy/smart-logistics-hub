# FMS 웹 API 명세서

> FMS 서버 ↔ 웹 UI 간 통신 인터페이스 정의
> 프로토콜: **WebSocket** (실시간) + **REST** (조회/조작)

---

## 1. WebSocket — 실시간 스트리밍

### 연결

```
ws://{host}:{port}/ws
```

모든 메시지는 JSON 형식이며, `type` 필드로 구분합니다.

---

### 1-1. `cart_status` — 로봇 상태 (서버→클라이언트)

> gRPC CartStatus 수신 시 즉시 브로드캐스트

```jsonc
{
  "type": "cart_status",
  "data": {
    "cart_id": 1,
    "x": 12.45,
    "y": 8.32,
    "yaw": 1.57,
    "state": "CART_STATE_MOVING",
    // "CART_STATE_IDLE" | "CART_STATE_MOVING" | "CART_STATE_AVOIDING"
    // "CART_STATE_WORKING" | "CART_STATE_CHARGING" | "CART_STATE_ERROR"
    "battery_level": 87.5,
    "current_mission_id": "mission_001",
    "last_processed_node_id": "node_pick_A_001",
    "last_action_result": "RESULT_SUCCESS",
    // "RESULT_UNKNOWN" | "RESULT_SUCCESS" | "RESULT_FAILED_GENERIC"
    // "RESULT_PICKUP_FAILED" | "RESULT_PATH_BLOCKED"
    "timestamp": "2026-03-12T14:00:00.123Z"
  }
}
```

---

### 1-2. `mission_event` — 미션 이벤트 (서버→클라이언트)

> 미션 상태 변경, 노드 완료/실패 시 push

```jsonc
{
  "type": "mission_event",
  "event": "NODE_COMPLETED",
  // "MISSION_STARTED" | "NODE_COMPLETED" | "NODE_FAILED"
  // "MISSION_COMPLETED" | "MISSION_FAILED"
  "data": {
    "mission_id": "mission_001",
    "cart_id": 1,
    "order_id": 42,            // nullable
    "node_id": "node_pick_A_001",
    "action": "ACTION_PICKUP",
    "result": "RESULT_SUCCESS",
    "timestamp": "2026-03-12T14:00:05.000Z"
  }
}
```

---

### 1-3. `order_event` — 주문 이벤트 (서버→클라이언트)

> 주문 상태 변경 시 push

```jsonc
{
  "type": "order_event",
  "event": "ORDER_FULFILLED",
  // "ORDER_CREATED" | "ORDER_ASSIGNED" | "ORDER_FULFILLED" | "ORDER_CANCELLED"
  "data": {
    "order_id": 42,
    "order_number": "ORD-20260312-0042",
    "status": "FULFILLED",
    "timestamp": "2026-03-12T14:01:00.000Z"
  }
}
```

---

### 1-4. `alert` — 알림 (서버→클라이언트)

> 이상 상황 발생 시 push

```jsonc
{
  "type": "alert",
  "severity": "WARNING",
  // "INFO" | "WARNING" | "CRITICAL"
  "data": {
    "alert_type": "PICKUP_FAILED",
    // "PICKUP_FAILED" | "PATH_BLOCKED" | "BATTERY_LOW"
    // "CART_ERROR" | "HUMAN_ASSIST_REQUIRED"
    "cart_id": 3,
    "message": "카트 3: A_012 선반 피킹 실패, 휴먼 에러 처리 필요",
    "timestamp": "2026-03-12T14:02:00.000Z"
  }
}
```

---

## 2. REST API — 실시간 대시보드 집계

### 2-1. `GET /api/dashboard/orders` — 주문 현황

> 현재 세션의 주문 집계

**Response**

```jsonc
{
  "session_id": 1,
  "total": 450,
  "pending": 12,
  "processing": 8,
  "fulfilled": 425,
  "cancelled": 5,
  "fulfillment_rate": 0.944,
  "avg_wait_time_sec": 3.2,          // 주문→미션 배정 평균 대기 시간
  "avg_fulfillment_time_sec": 45.7   // 주문→완료 평균 처리 시간
}
```

---

### 2-2. `GET /api/dashboard/missions` — 미션 현황

> 현재 세션의 미션 집계

**Response**

```jsonc
{
  "session_id": 1,
  "total": 520,
  "pending": 5,
  "in_progress": 10,
  "completed": 498,
  "failed": 4,
  "aborted": 3,
  "success_rate": 0.987,
  "avg_duration_sec": 38.4,
  "pickup_failures": 6,
  "path_blocked_events": 3,
  "human_assist_pending": 1          // 현재 휴먼 에러 처리 대기 중
}
```

---

### 2-3. `GET /api/dashboard/carts` — 로봇 현황

> 전체 카트의 현재 상태 목록

**Response**

```jsonc
{
  "summary": {
    "total": 10,
    "idle": 3,
    "moving": 4,
    "working": 2,
    "charging": 1,
    "error": 0,
    "avg_battery": 72.3
  },
  "carts": [
    {
      "cart_id": 1,
      "state": "CART_STATE_MOVING",
      "battery_level": 85.2,
      "current_mission_id": "mission_001",
      "missions_completed": 12       // 이번 세션 내 완료 미션 수
    }
    // ...
  ]
}
```

---

### 2-4. `GET /api/dashboard/inventory` — 재고 현황

> 카테고리별 재고 요약

**Response**

```jsonc
{
  "total_totes": 6400,
  "stockout_totes": 24,              // quantity = 0
  "in_transit_totes": 3,             // 현재 이동 중
  "categories": [
    {
      "category_code": "A",
      "name": "음식/음료",
      "total_totes": 1600,           // 64선반 × 25
      "stockout_totes": 8,
      "depletion_rate": 0.15         // 초기 대비 소진 비율
    }
    // ...B~G
  ]
}
```

---

## 3. REST API — 시뮬레이션 세션 관리

### 3-1. `POST /api/sessions` — 세션 생성 (시뮬레이션 시작)

**Request**

```jsonc
{
  "name": "로봇 10대, 초당 주문 10개",
  "description": "기본 시나리오 30분 시뮬",
  "params": {
    "robot_count": 10,
    "order_rate_per_sec": 10,
    "duration_min": 30
  }
}
```

**Response**

```jsonc
{
  "session_id": 1,
  "status": "RUNNING",
  "started_at": "2026-03-12T14:00:00Z"
}
```

---

### 3-2. `PATCH /api/sessions/{session_id}` — 세션 종료

**Request**

```jsonc
{
  "status": "COMPLETED"
  // "COMPLETED" | "ABORTED"
}
```

**Response**

```jsonc
{
  "session_id": 1,
  "status": "COMPLETED",
  "finished_at": "2026-03-12T14:30:00Z",
  "result_summary": { /* 자동 집계된 결과 (3-3 응답과 동일 형태) */ }
}
```

---

### 3-3. `GET /api/sessions` — 세션 목록

**Query Params**: `?status=COMPLETED` (선택)

**Response**

```jsonc
{
  "sessions": [
    {
      "session_id": 1,
      "name": "로봇 10대, 초당 주문 10개",
      "params": { "robot_count": 10, "order_rate_per_sec": 10, "duration_min": 30 },
      "status": "COMPLETED",
      "started_at": "2026-03-12T14:00:00Z",
      "finished_at": "2026-03-12T14:30:00Z",
      "duration_sec": 1800
    }
    // ...
  ]
}
```

---

### 3-4. `GET /api/sessions/{session_id}/result` — 세션 상세 결과

**Response**

```jsonc
{
  "session_id": 1,
  "name": "로봇 10대, 초당 주문 10개",
  "params": { "robot_count": 10, "order_rate_per_sec": 10, "duration_min": 30 },
  "duration_sec": 1800,

  "orders": {
    "total": 1800,
    "fulfilled": 1742,
    "cancelled": 58,
    "fulfillment_rate": 0.967,
    "avg_wait_time_sec": 3.2,
    "avg_fulfillment_time_sec": 45.2,
    "top_items": [
      { "sku": "A001", "name": "생수 500ml", "pick_count": 42 }
      // ...TOP N
    ]
  },

  "missions": {
    "total": 520,
    "completed": 510,
    "failed": 7,
    "aborted": 3,
    "success_rate": 0.981,
    "avg_duration_sec": 38.4,
    "avg_travel_time_sec": 22.1,
    "avg_work_time_sec": 16.3,
    "pickup_failure_rate": 0.012,
    "path_blocked_count": 7
  },

  "carts": [
    {
      "cart_id": 1,
      "missions_completed": 52,
      "total_distance_m": 1245.8,
      "utilization_rate": 0.82,       // (전체 - IDLE) / 전체
      "charge_count": 2,
      "total_charge_time_sec": 360,
      "final_battery": 68.5
    }
    // ...카트별
  ],

  "errors": {
    "pickup_failures": 12,
    "human_assist_count": 8,
    "avg_human_assist_wait_sec": 15.3,
    "avg_failure_to_resolution_sec": 42.7,
    "path_blocked_count": 7,
    "cart_errors": 1
  },

  "inventory": {
    "stockout_totes": 24,
    "categories": [
      {
        "category_code": "A",
        "name": "음식/음료",
        "depletion_rate": 0.15,
        "total_picked": 384
      }
      // ...
    ]
  }
}
```

---

### 3-5. `GET /api/sessions/compare` — 세션 간 비교

**Query Params**: `?ids=1,2,3`

**Response**

```jsonc
{
  "sessions": [
    {
      "session_id": 1,
      "name": "로봇 10대, 초당 주문 10개",
      "params": { "robot_count": 10, "order_rate_per_sec": 10 },
      "kpi": {
        "fulfillment_rate": 0.967,
        "avg_fulfillment_time_sec": 45.2,
        "mission_success_rate": 0.981,
        "avg_robot_utilization": 0.82,
        "pickup_failure_rate": 0.012,
        "stockout_totes": 24
      }
    },
    {
      "session_id": 2,
      "name": "로봇 5대, 초당 주문 10개",
      "params": { "robot_count": 5, "order_rate_per_sec": 10 },
      "kpi": {
        "fulfillment_rate": 0.831,
        "avg_fulfillment_time_sec": 78.9,
        "mission_success_rate": 0.964,
        "avg_robot_utilization": 0.95,
        "pickup_failure_rate": 0.018,
        "stockout_totes": 41
      }
    }
  ]
}
```
