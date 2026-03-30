# DB 덤프 가이드

## DB 접속 정보

| 항목 | 값 |
|------|-----|
| Host | 127.0.0.1 |
| Port | 5432 |
| Database | fms |
| User | fms |
| Password | ***REDACTED*** |

---

## 덤프 생성 방법

### Docker 컨테이너에서 직접 덤프

```bash
# FMS 배포 서버에서 실행

# 1. 전체 덤프 (스키마 + 데이터)
docker exec fms-db pg_dump -U fms fms > fms_dump_$(date +%Y%m%d).sql

# 2. 스키마만 덤프 (데이터 제외)
docker exec fms-db pg_dump -U fms --schema-only fms > fms_schema_$(date +%Y%m%d).sql

# 3. 데이터만 덤프 (스키마 제외)
docker exec fms-db pg_dump -U fms --data-only fms > fms_data_$(date +%Y%m%d).sql
```

### 로컬 psql 클라이언트로 덤프 (서버에 접속 후)

```bash
# DB 포트가 127.0.0.1:5432로만 열려 있으므로 서버에서 실행
PGPASSWORD=***REDACTED*** pg_dump -h 127.0.0.1 -p 5432 -U fms fms > fms_dump_$(date +%Y%m%d).sql
```

---

## 덤프 복원 방법

```bash
# 1. Docker 컨테이너 실행 중인 경우
cat fms_dump_YYYYMMDD.sql | docker exec -i fms-db psql -U fms fms

# 2. 로컬 psql 사용
PGPASSWORD=***REDACTED*** psql -h 127.0.0.1 -p 5432 -U fms fms < fms_dump_YYYYMMDD.sql
```

---

## 주의사항

- DB 포트(`5432`)는 `127.0.0.1`(localhost)에만 바인딩되어 있어 **외부에서 직접 접근 불가**
- 덤프 파일에 초기 시드 데이터 포함 여부 확인 (02_seed.sql, 03_zones.sql)
- 복원 전 기존 데이터 충돌 방지를 위해 스키마 초기화 고려:
  ```bash
  docker exec -i fms-db psql -U fms fms -c "DROP SCHEMA public CASCADE; CREATE SCHEMA public;"
  ```

---

## 초기 스키마 파일 위치

새로운 환경에 배포 시 Docker 빌드 과정에서 자동 초기화됨:

| 파일 | 역할 |
|------|------|
| `Digital Twin/FMS/db/fms.sql` | 메인 스키마 (테이블, 트리거, 뷰) |
| `Digital Twin/FMS/db/02_seed.sql` | 초기 시드 데이터 |
| `Digital Twin/FMS/db/03_zones.sql` | 구역(Zone) 초기 데이터 |

> Docker 이미지 빌드 시 위 SQL 파일들이 `/docker-entrypoint-initdb.d/`에 복사되어 컨테이너 최초 기동 시 자동 실행됩니다.

---

## ERD 주요 관계

```
categories (A~G 구역)
    └── items (SKU, 상품)
    └── shelves (선반 위치)
            └── shelf_slot_waypoints (선반 슬롯 웨이포인트)
            └── totes (토트 컨테이너)
                    └── order_lines (주문 라인)

carts (로봇)
    └── missions (미션)
            └── mission_nodes (미션 단계)

orders (주문)
    └── order_lines (주문 라인)
    └── missions (미션)

simulation_sessions (시뮬레이션 세션)
    └── orders
    └── missions

map_zones (특수 구역: 충전소, 출고, 재입고, 인간지원)
voice_logs (TTS/STT 로그)
cart_status_log (카트 상태 이벤트 이력)
tote_color_map (토트 색상 25종 참조 테이블)
```
