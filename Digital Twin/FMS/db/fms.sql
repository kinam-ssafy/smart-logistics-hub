-- =============================================================
-- FMS Database Schema
-- 기반: fms.proto (gRPC 명세) + Unity 창고 구조 + products.md
--
-- 좌표계 규칙:
--   Unity 공간 (Y-up): position_x / position_z  (바닥 평면 = X/Z)
--   ROS2 / proto 공간:  x / y                    (바닥 평면 = X/Y)
--   변환: ros_x = unity_x − origin_x,  ros_y = unity_z − origin_y
--         (origin 값은 고정 하드코딩, PGM/YAML 기준)
--
-- 계층 구조:
--   simulation_sessions (시뮬레이션 세션)
--     └─ orders / order_lines          ← WMS 주문
--     └─ missions / mission_nodes      ← 로봇 미션
--     └─ cart_status_log               ← 카트 이벤트 로그 (상태전환/에러/완료 시점만)
--
--   category (A~G, 7개 구역)
--     └─ items (256종)
--          └─ shelves (256개, 1선반 = 1 SKU)
--               └─ shelf_slot_waypoints (1280개, Unity + ROS2 좌표)
--               └─ totes (6400개, 5층 × 5열, quantity 포함)
--                    └─ 색상: tote_color_map 조인
--
-- 선반 구성:
--   A(음식/음료) 64 | B(주방/식기) 48 | C(전자기기) 32
--   D(문구/사무) 32 | E(패션/의류) 32 | F(생활잡화) 32 | G(용기/병) 16
--   → 합계 256개
-- =============================================================


-- =============================================================
-- 0-A. categories — 구역 마스터 (7개)
-- =============================================================
CREATE TABLE categories (
    category_code  CHAR(1)      PRIMARY KEY CHECK (category_code IN ('A','B','C','D','E','F','G')),
    name_ko        VARCHAR(50)  NOT NULL,
    name_en        VARCHAR(50)  NOT NULL,
    shelf_count    INT          NOT NULL    -- A=64, B=48, C~F=32, G=16
);

INSERT INTO categories VALUES
('A', '음식/음료',   'Food & Drink',            64),
('B', '주방/식기',   'Kitchenware & Tableware',  48),
('C', '전자기기',    'Electronics',              32),
('D', '문구/사무',   'Stationery & Office',      32),
('E', '패션/의류',   'Fashion & Clothing',       32),
('F', '생활잡화',    'Household Goods',          32),
('G', '용기/병',     'Containers & Bottles',     16);


-- =============================================================
-- 0-B. tote_color_map — Tote 위치별 색상 (25가지, 불변)
--      floor_level(1~5) × slot_index(1~5) → color_hex
-- =============================================================
CREATE TABLE tote_color_map (
    floor_level  INT         NOT NULL CHECK (floor_level BETWEEN 1 AND 5),
    slot_index   INT         NOT NULL CHECK (slot_index  BETWEEN 1 AND 5),
    color_name   VARCHAR(20) NOT NULL,
    color_hex    CHAR(7)     NOT NULL,
    PRIMARY KEY (floor_level, slot_index)
);

INSERT INTO tote_color_map VALUES
(1,1,'빨강',  '#FF2020'), (1,2,'진빨강','#CC0000'), (1,3,'산호색','#FF6B6B'),
(1,4,'분홍',  '#FF69B4'), (1,5,'진분홍','#C71585'),
(2,1,'주황',  '#FF6600'), (2,2,'진주황','#CC4400'), (2,3,'살구색','#FFAA66'),
(2,4,'노랑',  '#FFD700'), (2,5,'겨자색','#B8860B'),
(3,1,'연두',  '#7FFF00'), (3,2,'초록',  '#00BB00'), (3,3,'진초록','#006400'),
(3,4,'청록',  '#00CED1'), (3,5,'올리브','#808000'),
(4,1,'하늘',  '#00BFFF'), (4,2,'파랑',  '#1E5BFF'), (4,3,'진파랑','#00008B'),
(4,4,'남색',  '#1A237E'), (4,5,'청색',  '#006994'),
(5,1,'보라',  '#7B2FBE'), (5,2,'연보라','#BF7FFF'), (5,3,'자주',  '#800080'),
(5,4,'회색',  '#808080'), (5,5,'흰색',  '#F0F0F0');


-- =============================================================
-- 0-C. simulation_sessions — 시뮬레이션 세션 관리
--      DT 시나리오별 파라미터 + 결과를 세션 단위로 보존.
--      운영 테이블(missions, cart_status_log 등)은 session_id FK로 연결.
-- =============================================================
CREATE TABLE simulation_sessions (
    session_id      SERIAL       PRIMARY KEY,
    name            VARCHAR(200) NOT NULL,
    -- 예) "로봇 10대, 초당 주문 10개, 30분"
    description     TEXT,
    params          JSONB        NOT NULL DEFAULT '{}',
    -- 예) {"robot_count": 10, "order_rate_per_sec": 10, "duration_min": 30}
    result_summary  JSONB,
    -- 시뮬 종료 시 집계. 예) {"total_orders": 1800, "avg_fulfillment_sec": 45.2,
    --   "total_missions": 520, "failed_missions": 3, "avg_battery_at_end": 62.5}
    status          VARCHAR(20)  NOT NULL DEFAULT 'RUNNING'
        CHECK (status IN ('RUNNING', 'COMPLETED', 'ABORTED')),
    started_at      TIMESTAMP    NOT NULL DEFAULT NOW(),
    finished_at     TIMESTAMP
);


-- =============================================================
-- 1. items — 상품 마스터 (256종)
--    선반 1개당 1 SKU 고정.
--    quantity_per_tote: Tote 1개의 기본 재고 수량 (0 허용: 품절 상태 표현 가능)
-- =============================================================
CREATE TABLE items (
    item_id            SERIAL       PRIMARY KEY,
    sku                VARCHAR(10)  UNIQUE NOT NULL,
    -- 형식: "{category}{shelf_number:03d}"  예) "A001", "B048", "G016"
    name               VARCHAR(200) NOT NULL,
    category_code      CHAR(1)      NOT NULL REFERENCES categories(category_code),
    shelf_number       INT          NOT NULL,
    -- 카테고리 내 선반 번호 (A: 1~64, B: 1~48, C~F: 1~32, G: 1~16)
    quantity_per_tote  INT          NOT NULL DEFAULT 10 CHECK (quantity_per_tote >= 0),
    UNIQUE (category_code, shelf_number)
);

CREATE INDEX idx_items_category ON items (category_code);


-- =============================================================
-- 2. shelves — 선반 레지스트리 (256개)
--    unity_name: Unity 씬 GameObject 명 ("Shelf_5floor_A (1)")
--    position_x/z: Unity 좌표계 (Y-up, 바닥 = X/Z)
-- =============================================================
CREATE TABLE shelves (
    shelf_id      SERIAL       PRIMARY KEY,
    shelf_code    VARCHAR(10)  UNIQUE NOT NULL,
    -- 형식: "{category}_{shelf_number:03d}"  예) "A_001", "G_016"
    unity_name    VARCHAR(60)  NOT NULL,
    category_code CHAR(1)      NOT NULL REFERENCES categories(category_code),
    shelf_number  INT          NOT NULL,
    item_id       INT          NOT NULL REFERENCES items(item_id),
    position_x    FLOAT        NOT NULL DEFAULT 0,  -- Unity X
    position_z    FLOAT        NOT NULL DEFAULT 0,  -- Unity Z
    UNIQUE (category_code, shelf_number)
);

CREATE INDEX idx_shelves_category ON shelves (category_code);
CREATE INDEX idx_shelves_item_id  ON shelves (item_id);


-- =============================================================
-- 2-B. shelf_slot_waypoints — 슬롯(열)별 로봇 접근 좌표 (1280개)
--      선반당 5열, 열마다 로봇이 서야 할 위치가 다름.
--      Unity 좌표 + ROS2 변환 좌표를 함께 저장 (origin 하드코딩 기준).
-- =============================================================
CREATE TABLE shelf_slot_waypoints (
    shelf_id     INT   NOT NULL REFERENCES shelves(shelf_id),
    slot_index   INT   NOT NULL CHECK (slot_index BETWEEN 1 AND 5),
    waypoint_x   FLOAT NOT NULL,  -- Unity X
    waypoint_z   FLOAT NOT NULL,  -- Unity Z
    ros_x        FLOAT NOT NULL DEFAULT 0,  -- ROS2 X (= waypoint_x − origin_x)
    ros_y        FLOAT NOT NULL DEFAULT 0,  -- ROS2 Y (= waypoint_z − origin_y)
    PRIMARY KEY (shelf_id, slot_index)
);

CREATE INDEX idx_shelf_slot_waypoints_shelf_id ON shelf_slot_waypoints (shelf_id);


-- =============================================================
-- 2-C. map_zones — 맵 내 특수 구역 좌표
--      보충/반출/충전/휴먼에러 등 로봇이 방문해야 하는 구역.
--      FMS가 미션 노드 생성 시 좌표를 여기서 조회.
-- =============================================================
CREATE TABLE map_zones (
    zone_id        SERIAL       PRIMARY KEY,
    zone_type      VARCHAR(30)  NOT NULL
        CHECK (zone_type IN (
            'RESTOCK',        -- 재고 보충 구역 (카테고리별)
            'HUMAN_ASSIST',   -- 휴먼 에러 처리 구역
            'DROPOFF',        -- 반출 구역
            'CHARGE',         -- 충전 구역
            'STANDBY'         -- 대기 구역
        )),
    name           VARCHAR(100) NOT NULL,
    -- 예) "A구역 보충대", "충전소 1", "반출구 동쪽"
    category_code  CHAR(1)      REFERENCES categories(category_code),
    -- RESTOCK일 때만 사용 (어떤 카테고리의 보충 구역인지), 나머지는 NULL
    waypoint_x     FLOAT        NOT NULL,  -- Unity X
    waypoint_z     FLOAT        NOT NULL,  -- Unity Z
    ros_x          FLOAT        NOT NULL,  -- ROS2 X
    ros_y          FLOAT        NOT NULL   -- ROS2 Y
);

CREATE INDEX idx_map_zones_type ON map_zones (zone_type);
CREATE INDEX idx_map_zones_category ON map_zones (category_code);


-- =============================================================
-- 3. carts — 로봇 카트 레지스트리
--    cart_id: SERIAL (INT). proto에서도 int32.
--    좌표계: ROS2 (x/y)
-- =============================================================
CREATE TABLE carts (
    cart_id            SERIAL       PRIMARY KEY,
    current_x          FLOAT        NOT NULL DEFAULT 0,  -- ROS2 x
    current_y          FLOAT        NOT NULL DEFAULT 0,  -- ROS2 y
    current_yaw        FLOAT        NOT NULL DEFAULT 0,
    state              VARCHAR(30)  NOT NULL DEFAULT 'CART_STATE_IDLE'
        CHECK (state IN (
            'CART_STATE_IDLE',
            'CART_STATE_MOVING',
            'CART_STATE_AVOIDING',
            'CART_STATE_WORKING',
            'CART_STATE_CHARGING',
            'CART_STATE_ERROR'
        )),
    battery_level      FLOAT        NOT NULL DEFAULT 100.0,
    home_zone_id       INT          REFERENCES map_zones(zone_id),
    -- 카트-충전구역 1:1 매핑 (충전 복귀 시 목적지)
    current_mission_id VARCHAR(100),
    created_at         TIMESTAMP    NOT NULL DEFAULT NOW(),
    updated_at         TIMESTAMP    NOT NULL DEFAULT NOW()
);


-- =============================================================
-- 4. totes — Tote 레지스트리 (6400개)
--    선반당 25개: floor 1~5 × slot 1~5
--    color는 tote_color_map(floor_level, slot_index) 조인으로 조회
--    barcode = proto MissionNode.target_item
--    quantity: 재고 수량 (0 허용, 초기값 = items.quantity_per_tote)
-- =============================================================
CREATE TABLE totes (
    tote_id       SERIAL       PRIMARY KEY,
    barcode       VARCHAR(60)  UNIQUE NOT NULL,
    -- 형식: "TOTE_{shelf_code}_F{floor}_C{slot}"
    --   예) "TOTE_A_001_F2_C4" → A구역 1번 선반, 2층, 4열
    shelf_id      INT          NOT NULL REFERENCES shelves(shelf_id),
    floor_level   INT          NOT NULL CHECK (floor_level BETWEEN 1 AND 5),
    slot_index    INT          NOT NULL CHECK (slot_index  BETWEEN 1 AND 5),
    quantity      INT          NOT NULL DEFAULT 0 CHECK (quantity >= 0),
    status        VARCHAR(20)  NOT NULL DEFAULT 'ON_SHELF'
        CHECK (status IN ('ON_SHELF', 'IN_TRANSIT', 'ON_PALETTE', 'EMPTY')),
    held_by_cart  INT          REFERENCES carts(cart_id),
    updated_at    TIMESTAMP    NOT NULL DEFAULT NOW(),
    UNIQUE (shelf_id, floor_level, slot_index),
    FOREIGN KEY (floor_level, slot_index) REFERENCES tote_color_map(floor_level, slot_index)
);

CREATE INDEX idx_totes_shelf_id ON totes (shelf_id);
CREATE INDEX idx_totes_barcode  ON totes (barcode);
CREATE INDEX idx_totes_status   ON totes (status);


-- =============================================================
-- [편의 뷰] v_tote_full — Tote 전체 정보 조인
--    category / shelf / tote / item / color / 재고 한 번에 조회
-- =============================================================
CREATE VIEW v_tote_full AS
SELECT
    t.tote_id,
    t.barcode,
    t.floor_level,
    t.slot_index,
    m.color_hex,
    m.color_name,
    t.status,
    t.held_by_cart,
    t.quantity,
    s.shelf_id,
    s.shelf_code,
    s.unity_name   AS shelf_unity_name,
    s.position_x,
    s.position_z,
    w.waypoint_x,
    w.waypoint_z,
    w.ros_x,
    w.ros_y,
    i.item_id,
    i.sku,
    i.name         AS item_name,
    i.quantity_per_tote,
    c.category_code,
    c.name_ko      AS category_name
FROM totes                     t
JOIN shelves                   s  ON t.shelf_id    = s.shelf_id
JOIN items                     i  ON s.item_id     = i.item_id
JOIN categories                c  ON i.category_code = c.category_code
JOIN tote_color_map            m  ON t.floor_level = m.floor_level
                                 AND t.slot_index  = m.slot_index
LEFT JOIN shelf_slot_waypoints w  ON t.shelf_id    = w.shelf_id
                                 AND t.slot_index  = w.slot_index;


-- =============================================================
-- 5. orders — WMS 주문 (시뮬레이션 목데이터 주입 대상)
--    업계 표준: order → order_lines (주문 헤더-라인 구조)
--    session_id로 시뮬레이션 세션에 종속.
-- =============================================================
CREATE TABLE orders (
    order_id      SERIAL       PRIMARY KEY,
    session_id    INT          NOT NULL REFERENCES simulation_sessions(session_id),
    order_number  VARCHAR(50)  UNIQUE NOT NULL,
    -- 형식: "ORD-{YYYYMMDD}-{seq:04d}"  예) "ORD-20260312-0001"
    status        VARCHAR(20)  NOT NULL DEFAULT 'PENDING'
        CHECK (status IN ('PENDING', 'PROCESSING', 'FULFILLED', 'CANCELLED')),
    priority      INT          NOT NULL DEFAULT 0,
    -- 0=일반, 1=긴급 등 (향후 확장 가능)
    created_at    TIMESTAMP    NOT NULL DEFAULT NOW(),
    assigned_at   TIMESTAMP,
    -- FMS가 이 주문을 미션으로 변환한 시각
    -- 대기 시간 = assigned_at - created_at
    fulfilled_at  TIMESTAMP
);

CREATE INDEX idx_orders_session_id ON orders (session_id);
CREATE INDEX idx_orders_status     ON orders (status);


-- =============================================================
-- 5-B. order_lines — 주문 라인 (주문당 복수 상품)
--      item_id로 어떤 상품을, quantity로 얼마나 요청했는지 기록.
-- =============================================================
CREATE TABLE order_lines (
    line_id       SERIAL       PRIMARY KEY,
    order_id      INT          NOT NULL REFERENCES orders(order_id),
    item_id       INT          NOT NULL REFERENCES items(item_id),
    quantity      INT          NOT NULL CHECK (quantity > 0),
    status        VARCHAR(20)  NOT NULL DEFAULT 'PENDING'
        CHECK (status IN ('PENDING', 'ALLOCATED', 'PICKED', 'FULFILLED')),
    allocated_tote_id  INT     REFERENCES totes(tote_id)
    -- FMS가 피킹 대상 Tote를 배정하면 여기에 기록
);

CREATE INDEX idx_order_lines_order_id ON order_lines (order_id);
CREATE INDEX idx_order_lines_item_id  ON order_lines (item_id);
CREATE INDEX idx_order_lines_status   ON order_lines (status);


-- =============================================================
-- 6. missions — 미션 레코드 (proto MissionCommand 기반)
--    session_id: 어떤 시뮬레이션 세션의 미션인지
--    order_id: 어떤 주문으로 인해 생성된 미션인지 (NULL 가능: 충전/리밸런싱 등)
-- =============================================================
CREATE TABLE missions (
    mission_id         VARCHAR(100) PRIMARY KEY,
    session_id         INT          NOT NULL REFERENCES simulation_sessions(session_id),
    cart_id            INT          NOT NULL REFERENCES carts(cart_id),
    order_id           INT          REFERENCES orders(order_id),
    parent_mission_id  VARCHAR(100) REFERENCES missions(mission_id),
    -- 예외 발생으로 파생된 미션일 경우, 원래 미션 ID 참조
    -- 예) 피킹 실패 → 휴먼 에러 처리 미션, NULL이면 최초 배정 미션
    command_type  VARCHAR(20)  NOT NULL DEFAULT 'CMD_MISSION'
        CHECK (command_type IN ('CMD_MISSION', 'CMD_ESTOP', 'CMD_RESUME')),
    status        VARCHAR(20)  NOT NULL DEFAULT 'PENDING'
        CHECK (status IN ('PENDING', 'IN_PROGRESS', 'COMPLETED', 'FAILED', 'ABORTED')),
    created_at    TIMESTAMP    NOT NULL DEFAULT NOW(),
    started_at    TIMESTAMP,
    completed_at  TIMESTAMP
);

CREATE INDEX idx_missions_session_id ON missions (session_id);
CREATE INDEX idx_missions_cart_id    ON missions (cart_id);
CREATE INDEX idx_missions_order_id   ON missions (order_id);
CREATE INDEX idx_missions_status     ON missions (status);


-- =============================================================
-- 7. mission_nodes — 미션 노드 (proto MissionNode 기반)
--    target_x/y: ROS2 좌표계
-- =============================================================
CREATE TABLE mission_nodes (
    node_id         VARCHAR(100) PRIMARY KEY,
    mission_id      VARCHAR(100) NOT NULL REFERENCES missions(mission_id),
    sequence_order  INT          NOT NULL,
    target_x        FLOAT        NOT NULL,  -- ROS2 x
    target_y        FLOAT        NOT NULL,  -- ROS2 y
    action          VARCHAR(30)  NOT NULL
        CHECK (action IN (
            'ACTION_NONE',
            'ACTION_PICKUP',
            'ACTION_DROPOFF',
            'ACTION_CHARGE',
            'ACTION_HUMAN_ASSIST',
            'ACTION_RESTOCK'
        )),
    target_item     VARCHAR(60),
    -- totes.barcode 값 (FK 아님: 미션 생성 시점 유연성 확보)
    target_quantity INT          NOT NULL DEFAULT 1,
    target_floor    INT          NOT NULL DEFAULT 0,
    status          VARCHAR(20)  NOT NULL DEFAULT 'PENDING'
        CHECK (status IN ('PENDING', 'IN_PROGRESS', 'COMPLETED', 'FAILED', 'SKIPPED')),
    result          VARCHAR(30)
        CHECK (result IS NULL OR result IN (
            'RESULT_UNKNOWN',
            'RESULT_SUCCESS',
            'RESULT_FAILED_GENERIC',
            'RESULT_PICKUP_FAILED',
            'RESULT_PATH_BLOCKED'
        )),
    arrived_at      TIMESTAMP,
    -- 로봇이 목표 좌표에 도착한 시각
    -- 이동 시간 = arrived_at - 이전 노드.processed_at
    -- 작업 시간 = processed_at - arrived_at
    processed_at    TIMESTAMP,
    UNIQUE (mission_id, sequence_order)
);

CREATE INDEX idx_mission_nodes_mission_id ON mission_nodes (mission_id);


-- =============================================================
-- 8. cart_status_log — 카트 이벤트 로그
--    10Hz 전체 위치를 저장하지 않음.
--    의미 있는 이벤트 시점에만 INSERT:
--      - 상태 전환 (IDLE→MOVING, MOVING→ERROR 등)
--      - 노드 도착 / 완료 (arrived_at, processed_at 은 mission_nodes 에 기록)
--      - 에러 / 피킹 실패 / 경로 차단 발생
--      - 미션 완료
--    실시간 위치는 메모리(CartStateCache)에서만 관리.
--    좌표(x/y)는 이벤트 발생 시점의 스냅샷으로만 기록.
-- =============================================================
CREATE TABLE cart_status_log (
    log_id              BIGSERIAL   PRIMARY KEY,
    session_id          INT         NOT NULL REFERENCES simulation_sessions(session_id),
    cart_id             INT         NOT NULL REFERENCES carts(cart_id),
    event_type          VARCHAR(30) NOT NULL
        CHECK (event_type IN (
            'STATE_CHANGE',     -- 카트 상태 전환
            'NODE_ARRIVED',     -- 미션 노드 도착
            'ACTION_RESULT',    -- 액션 결과 (PICKUP_FAILED, PATH_BLOCKED 등)
            'MISSION_COMPLETE', -- 미션 완료
            'MISSION_ABORT'     -- 미션 중단
        )),
    x                   FLOAT       NOT NULL,  -- ROS2 x (이벤트 시점 스냅샷)
    y                   FLOAT       NOT NULL,  -- ROS2 y (이벤트 시점 스냅샷)
    state               VARCHAR(30) NOT NULL,
    battery_level       FLOAT       NOT NULL,
    current_mission_id  VARCHAR(100),
    last_node_id        VARCHAR(100),
    last_action_result  VARCHAR(30),
    recorded_at         TIMESTAMP   NOT NULL
    -- CartStatus.timestamp 값 그대로 사용 (서버 NOW() 아님)
);

CREATE INDEX idx_cart_status_log_session_id  ON cart_status_log (session_id);
CREATE INDEX idx_cart_status_log_cart_id     ON cart_status_log (cart_id);
CREATE INDEX idx_cart_status_log_recorded_at ON cart_status_log (recorded_at);


-- =============================================================
-- 8-B. 음성 인식 로그
-- =============================================================
CREATE TABLE IF NOT EXISTS voice_logs (
    id          SERIAL PRIMARY KEY,
    text        TEXT NOT NULL,
    source      VARCHAR(10) NOT NULL DEFAULT 'stt',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_voice_logs_created_at ON voice_logs (created_at DESC);


-- =============================================================
-- 9. pg_notify 트리거 — FMS 서버에 이벤트 알림
--    Python 스크립트가 DB에 직접 INSERT/UPDATE하면
--    FMS 서버의 PgListener가 즉시 수신하여 처리.
-- =============================================================

-- 9-A. 세션 시작 알림
CREATE OR REPLACE FUNCTION notify_new_session() RETURNS TRIGGER AS $$
BEGIN
    PERFORM pg_notify('new_session', NEW.session_id::text);
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_new_session
    AFTER INSERT ON simulation_sessions
    FOR EACH ROW EXECUTE FUNCTION notify_new_session();

-- 9-B. 주문 생성 알림
CREATE OR REPLACE FUNCTION notify_new_order() RETURNS TRIGGER AS $$
BEGIN
    PERFORM pg_notify('new_order', NEW.order_id::text);
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_new_order
    AFTER INSERT ON orders
    FOR EACH ROW EXECUTE FUNCTION notify_new_order();

-- 9-C. 세션 종료 알림 (status가 COMPLETED 또는 ABORTED로 변경될 때)
CREATE OR REPLACE FUNCTION notify_end_session() RETURNS TRIGGER AS $$
BEGIN
    IF OLD.status = 'RUNNING' AND NEW.status IN ('COMPLETED', 'ABORTED') THEN
        PERFORM pg_notify('end_session', NEW.session_id::text);
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_end_session
    AFTER UPDATE ON simulation_sessions
    FOR EACH ROW EXECUTE FUNCTION notify_end_session();


-- =============================================================
-- 계층 구조 요약
-- =============================================================
--
--  simulation_sessions
--    ├─ orders                       ← WMS 주문 (목데이터 주입)
--    │    └─ order_lines             ← 주문 라인 (item_id, quantity)
--    ├─ missions                     ← 로봇 미션 (order_id FK로 주문 추적)
--    │    └─ mission_nodes           ← 미션 노드 (target_x/y = ROS2 좌표)
--    └─ cart_status_log              ← 카트 이벤트 로그 (상태전환/노드도착/에러/완료 시점만)
--
--  categories (7)
--    └─ items (256)                  ← SKU, quantity_per_tote
--         └─ shelves (256)           ← 1선반 = 1 SKU (item_id FK)
--              ├─ shelf_slot_waypoints (1280) ← Unity + ROS2 좌표
--              └─ totes (6400)       ← floor×slot, quantity
--                   └─ color: tote_color_map 조인
--
--  tote_color_map (25)  ← floor×slot → color 참조 소스
--
--  carts (SERIAL)       ← 로봇 카트 (세션과 독립, 매 실행 리셋)
--
-- =============================================================
-- 시뮬레이션 운영 전략
-- =============================================================
-- [최초 1회 seed]
--   categories, tote_color_map     ← 위 INSERT로 완료
--   items                          ← products.md 256종 INSERT
--   shelves                        ← 256개 INSERT (unity_name 포함)
--   shelf_slot_waypoints           ← JSON 1280건 INSERT (ros_x/y 포함)
--   totes                          ← 6400개 INSERT
--     quantity 초기값              = items.quantity_per_tote
--
-- [시뮬레이션 시작]
--   INSERT INTO simulation_sessions (name, params) VALUES (...);
--   → 반환된 session_id를 이후 모든 운영 데이터에 사용
--
--   카트 상태 리셋:
--   UPDATE carts
--     SET state='CART_STATE_IDLE', current_x=0, current_y=0, current_yaw=0,
--         battery_level=100, current_mission_id=NULL, updated_at=NOW();
--
--   재고 리셋:
--   UPDATE totes
--     SET status='ON_SHELF', held_by_cart=NULL, updated_at=NOW();
--   UPDATE totes t
--     SET quantity = i.quantity_per_tote
--     FROM shelves s JOIN items i ON s.item_id = i.item_id
--     WHERE t.shelf_id = s.shelf_id;
--
-- [시뮬레이션 종료]
--   UPDATE simulation_sessions
--     SET status='COMPLETED', finished_at=NOW(),
--         result_summary = (집계 쿼리 결과 JSONB)
--     WHERE session_id = ?;
--
--   → 과거 세션 데이터는 삭제하지 않음 (세션 간 비교 분석 가능)
-- =============================================================
