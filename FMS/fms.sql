-- =============================================================
-- FMS Database Schema
-- 기반: fms.proto (gRPC 명세) + Unity 창고 구조 + products.md
--
-- 좌표계 규칙:
--   Unity 공간 (Y-up): position_x / position_z  (바닥 평면 = X/Z)
--   ROS2 / proto 공간:  x / y                    (바닥 평면 = X/Y)
--   변환: ros_x = unity_x − origin_x,  ros_y = unity_z − origin_y
--
-- 계층 구조:
--   category (A~G, 7개 구역)
--     └─ shelves (256개, 선반 1개 = SKU 1종 고정)
--          └─ shelf_slot_waypoints (1280개, 선반당 5열의 로봇 접근 좌표)
--          └─ totes (6400개, 선반당 25개: 5층 × 5열, quantity 포함)
--               └─ 색상: floor×slot → tote_color_map 조인 (totes에 중복 저장 안 함)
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
--      shelf_slot_waypoints.json 데이터를 여기에 적재.
--      좌표계: Unity (X/Z)
-- =============================================================
CREATE TABLE shelf_slot_waypoints (
    shelf_id     INT   NOT NULL REFERENCES shelves(shelf_id),
    slot_index   INT   NOT NULL CHECK (slot_index BETWEEN 1 AND 5),
    waypoint_x   FLOAT NOT NULL,  -- Unity X
    waypoint_z   FLOAT NOT NULL,  -- Unity Z
    PRIMARY KEY (shelf_id, slot_index)
);

CREATE INDEX idx_shelf_slot_waypoints_shelf_id ON shelf_slot_waypoints (shelf_id);


-- =============================================================
-- 3. carts — 로봇 카트 레지스트리
--    cart_id: SERIAL (INT). gRPC 레이어에서 cart_id.to_string() 으로 변환.
--    좌표계: ROS2 (x/y)
-- =============================================================
CREATE TABLE carts (
    cart_id            SERIAL       PRIMARY KEY,
    current_x          FLOAT        NOT NULL DEFAULT 0,  -- ROS2 x
    current_y          FLOAT        NOT NULL DEFAULT 0,  -- ROS2 y
    current_yaw        FLOAT        NOT NULL DEFAULT 0,
    state              VARCHAR(30)  NOT NULL DEFAULT 'CART_STATE_IDLE',
    -- CART_STATE_IDLE | CART_STATE_MOVING | CART_STATE_AVOIDING
    -- CART_STATE_WORKING | CART_STATE_CHARGING | CART_STATE_ERROR
    battery_level      FLOAT        NOT NULL DEFAULT 100.0,
    current_mission_id VARCHAR(100),
    created_at         TIMESTAMP    NOT NULL DEFAULT NOW(),
    updated_at         TIMESTAMP    NOT NULL DEFAULT NOW()
);


-- =============================================================
-- 4. totes — Tote 레지스트리 (6400개)
--    선반당 25개: floor 1~5 × slot 1~5
--    color는 tote_color_map(floor_level, slot_index) 조인으로 조회 (중복 저장 없음)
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
    status        VARCHAR(20)  NOT NULL DEFAULT 'ON_SHELF',
    -- ON_SHELF | IN_TRANSIT | ON_PALETTE | EMPTY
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
-- 5. missions — 미션 레코드 (proto MissionCommand 기반)
-- =============================================================
CREATE TABLE missions (
    mission_id    VARCHAR(100) PRIMARY KEY,
    cart_id       INT          NOT NULL REFERENCES carts(cart_id),
    command_type  VARCHAR(20)  NOT NULL DEFAULT 'CMD_MISSION',
    -- CMD_MISSION | CMD_ESTOP | CMD_RESUME
    status        VARCHAR(20)  NOT NULL DEFAULT 'PENDING',
    -- PENDING | IN_PROGRESS | COMPLETED | FAILED | ABORTED
    created_at    TIMESTAMP    NOT NULL DEFAULT NOW(),
    started_at    TIMESTAMP,
    completed_at  TIMESTAMP
);

CREATE INDEX idx_missions_cart_id ON missions (cart_id);
CREATE INDEX idx_missions_status  ON missions (status);


-- =============================================================
-- 6. mission_nodes — 미션 노드 (proto MissionNode 기반)
--    target_x/y: ROS2 좌표계 (shelf_slot_map_coords에서 변환된 값)
-- =============================================================
CREATE TABLE mission_nodes (
    node_id         VARCHAR(100) PRIMARY KEY,
    mission_id      VARCHAR(100) NOT NULL REFERENCES missions(mission_id),
    sequence_order  INT          NOT NULL,
    target_x        FLOAT        NOT NULL,  -- ROS2 x
    target_y        FLOAT        NOT NULL,  -- ROS2 y
    action          VARCHAR(30)  NOT NULL,
    -- ACTION_NONE | ACTION_PICKUP | ACTION_DROPOFF
    -- ACTION_CHARGE | ACTION_HUMAN_ASSIST | ACTION_RESTOCK
    target_item     VARCHAR(60),
    -- totes.barcode 값 (FK 아님: 미션 생성 시점 유연성 확보)
    target_quantity INT          NOT NULL DEFAULT 1,
    target_floor    INT          NOT NULL DEFAULT 0,
    status          VARCHAR(20)  NOT NULL DEFAULT 'PENDING',
    -- PENDING | IN_PROGRESS | COMPLETED | FAILED | SKIPPED
    result          VARCHAR(30),
    -- RESULT_UNKNOWN | RESULT_SUCCESS | RESULT_FAILED_GENERIC
    -- RESULT_PICKUP_FAILED | RESULT_PATH_BLOCKED
    processed_at    TIMESTAMP,
    UNIQUE (mission_id, sequence_order)
);

CREATE INDEX idx_mission_nodes_mission_id ON mission_nodes (mission_id);


-- =============================================================
-- 7. cart_status_log — 카트 상태 이력 (이벤트 소싱 / 경로 재현)
--    좌표계: ROS2 (x/y)
-- =============================================================
CREATE TABLE cart_status_log (
    log_id              BIGSERIAL   PRIMARY KEY,
    cart_id             INT         NOT NULL,
    x                   FLOAT       NOT NULL,  -- ROS2 x
    y                   FLOAT       NOT NULL,  -- ROS2 y
    yaw                 FLOAT       NOT NULL,
    state               VARCHAR(30) NOT NULL,
    battery_level       FLOAT       NOT NULL,
    current_mission_id  VARCHAR(100),
    last_node_id        VARCHAR(100),
    last_action_result  VARCHAR(30),
    recorded_at         TIMESTAMP   NOT NULL
    -- CartStatus.timestamp 값 그대로 사용 (서버 NOW() 아님)
);

CREATE INDEX idx_cart_status_log_cart_id     ON cart_status_log (cart_id);
CREATE INDEX idx_cart_status_log_recorded_at ON cart_status_log (recorded_at);


-- =============================================================
-- 8. slam_maps — SLAM 맵 메타데이터
--    로봇이 .yaml 파일로 전달한 맵 1개 = 1행.
--    PGM 바이너리는 로봇 로컬(map_server)에서 관리.
--    현재 유효 맵 = created_at DESC LIMIT 1 로 조회.
--    FMS는 origin_x/y/yaw 으로 Unity ↔ ROS2 좌표 변환을 수행한다.
-- =============================================================
CREATE TABLE slam_maps (
    map_id      SERIAL  PRIMARY KEY,
    resolution  FLOAT   NOT NULL,           -- 미터/픽셀 (예: 0.05)
    width_px    INT     NOT NULL,
    height_px   INT     NOT NULL,
    origin_x    FLOAT   NOT NULL DEFAULT 0, -- ROS2 맵 원점 X (yaml origin[0])
    origin_y    FLOAT   NOT NULL DEFAULT 0, -- ROS2 맵 원점 Y (yaml origin[1])
    origin_yaw  FLOAT   NOT NULL DEFAULT 0, -- yaml origin[2], 보통 0
    created_at  TIMESTAMP NOT NULL DEFAULT NOW()
);


-- =============================================================
-- 9. shelf_slot_map_coords — 슬롯별 ROS2 좌표 캐시
--    slam_maps 갱신 시 FMS 서버가 자동 재계산.
--    변환 공식: ros_x = waypoint_x − origin_x
--              ros_y = waypoint_z − origin_y
--    mission_nodes.target_x/y 생성 시 여기서 JOIN 한 번으로 조회.
-- =============================================================
CREATE TABLE shelf_slot_map_coords (
    shelf_id   INT  NOT NULL,
    slot_index INT  NOT NULL,
    map_id     INT  NOT NULL REFERENCES slam_maps(map_id),
    ros_x      FLOAT NOT NULL,  -- ROS2 map frame X (미터)
    ros_y      FLOAT NOT NULL,  -- ROS2 map frame Y (미터)
    pixel_u    INT   NOT NULL,  -- PGM 이미지 픽셀 U (Unity 시각화용)
    pixel_v    INT   NOT NULL,  -- PGM 이미지 픽셀 V (V 반전 적용)
    PRIMARY KEY (shelf_id, slot_index, map_id),
    FOREIGN KEY (shelf_id, slot_index) REFERENCES shelf_slot_waypoints(shelf_id, slot_index)
);

CREATE INDEX idx_shelf_slot_map_coords_map_id ON shelf_slot_map_coords (map_id);


-- =============================================================
-- 계층 구조 요약
-- =============================================================
--
--  categories (7)
--    └─ items (256)         ← SKU, quantity_per_tote
--         └─ shelves (256)  ← 1선반 = 1 SKU (item_id FK)
--              ├─ shelf_slot_waypoints (1280)  ← 열(slot)별 Unity 접근 좌표
--              └─ totes (6400)  ← floor×slot 위치, quantity
--                   └─ color: tote_color_map 조인 (totes에 저장 안 함)
--
--  tote_color_map (25)  ←  floor×slot → color 참조 소스
--
--  slam_maps  ←  로봇이 yaml 전달 시 INSERT (최신 행 = 현재 유효 맵)
--    └─ shelf_slot_map_coords (1280 × map)  ← Unity waypoint → ROS2 좌표
--
--  carts (SERIAL)
--    └─ missions
--         └─ mission_nodes  (target_x/y = shelf_slot_map_coords.ros_x/y)
--    └─ cart_status_log
--
-- =============================================================
-- 초기화 전략
-- =============================================================
-- [최초 1회 seed]
--   categories, tote_color_map     ← 위 INSERT로 완료
--   items                          ← products.md 256종 INSERT
--   shelves                        ← 256개 INSERT (unity_name 포함)
--   shelf_slot_waypoints           ← shelf_slot_waypoints.json 1280건 INSERT
--   totes                          ← 6400개 INSERT
--     quantity 초기값              = items.quantity_per_tote
--
-- [매 실행마다 리셋]
--   TRUNCATE cart_status_log, mission_nodes, missions RESTART IDENTITY CASCADE;
--
--   UPDATE carts
--     SET state='CART_STATE_IDLE', current_x=0, current_y=0, current_yaw=0,
--         battery_level=100, current_mission_id=NULL, updated_at=NOW();
--
--   UPDATE totes
--     SET status='ON_SHELF', held_by_cart=NULL, updated_at=NOW();
--
--   UPDATE totes t
--     SET quantity = i.quantity_per_tote
--     FROM shelves s
--     JOIN items   i ON s.item_id = i.item_id
--     WHERE t.shelf_id = s.shelf_id;
-- =============================================================
