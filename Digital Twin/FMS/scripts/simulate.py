#!/usr/bin/env python3
"""
FMS 시뮬레이션 스크립트
  - DB에 세션 생성 → 주문 생성 → 완료 대기 → 세션 종료
  - pg_notify 트리거가 FMS 서버에 자동으로 알림을 보냄
  - DB 또는 FMS 서버가 꺼져 있으면 시작하지 않음

사용법:
  python simulate.py
"""

import json
import random
import signal
import sys
import time
from datetime import datetime, timezone

import psycopg2
import psycopg2.extras
import requests


# ── 기본값 ──────────────────────────────────────────
DB_DSN = "host=localhost port=5432 dbname=fms user=fms password=***REDACTED***"
FMS_URL = "https://j14a604.p.ssafy.io"
POLL_INTERVAL_SEC = 5


# ── 전역 상태 (Ctrl+C 핸들러용) ─────────────────────
_conn = None
_session_id = None


def abort_session():
    """비정상 종료 시 세션을 ABORTED로 마킹"""
    global _conn, _session_id
    if _conn is None or _session_id is None:
        return
    try:
        with _conn.cursor() as cur:
            cur.execute(
                "UPDATE simulation_sessions "
                "SET status = 'ABORTED', finished_at = NOW() "
                "WHERE session_id = %s AND status = 'RUNNING'",
                (_session_id,),
            )
            _conn.commit()
            print(f"\n[ABORT] 세션 {_session_id}을 ABORTED로 마킹했습니다.")
    except Exception as e:
        print(f"\n[ABORT] 세션 마킹 실패: {e}")


def signal_handler(_sig, _frame):
    print("\n[SIGNAL] Ctrl+C 감지, 세션 중단 처리 중...")
    abort_session()
    sys.exit(1)


signal.signal(signal.SIGINT, signal_handler)
signal.signal(signal.SIGTERM, signal_handler)


# ── 사전 검증 ───────────────────────────────────────

def check_db():
    """DB 연결 가능 여부 확인"""
    try:
        conn = psycopg2.connect(DB_DSN, connect_timeout=5)
        conn.close()
        return True
    except Exception as e:
        print(f"  실패: {e}")
        return False


def check_fms():
    """FMS 서버 응답 확인 (GET /api/sessions 사용)"""
    try:
        resp = requests.get(f"{FMS_URL}/api/sessions", timeout=5)
        return resp.status_code < 500
    except Exception as e:
        print(f"  실패: {e}")
        return False


# ── 고정 파라미터 ──────────────────────────────────────

ROBOT_COUNT = 20
ORDER_COUNT = 20
MAX_ITEMS_PER_ORDER = 5
ORDER_INTERVAL_SEC = 6  # 주문 간 간격 (초)
# 첫 번째 주문: F 카테고리 선반 3번, 5번에서 각 1개씩 고정
FIRST_ORDER_SHELVES = [3, 5]


# ── 핵심 로직 ───────────────────────────────────────

def load_shelf_items(conn, category_code: str) -> dict[int, list[int]]:
    """카테고리 내 선반번호 → item_id 목록 매핑 반환"""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT shelf_number, item_id FROM items "
            "WHERE category_code = %s ORDER BY shelf_number, item_id",
            (category_code,),
        )
        rows = cur.fetchall()
    result: dict[int, list[int]] = {}
    for shelf_num, item_id in rows:
        result.setdefault(shelf_num, []).append(item_id)
    return result


def get_first_order_items(conn) -> list[int]:
    """F 카테고리 선반 3번, 5번에서 item_id 1개씩 반환 (고정)."""
    shelf_items = load_shelf_items(conn, "F")
    items = []
    for sn in FIRST_ORDER_SHELVES:
        if sn not in shelf_items:
            raise RuntimeError(f"F 카테고리 선반 {sn}번에 아이템이 없습니다.")
        items.append(random.choice(shelf_items[sn]))
    return items


def load_item_ids(conn, categories: list[str] | None = None, exclude_categories: list[str] | None = None) -> list[int]:
    """items 테이블에서 item_id 목록 조회.
    categories 지정 시 해당 카테고리만, exclude_categories 지정 시 해당 카테고리 제외."""
    with conn.cursor() as cur:
        if categories:
            cur.execute(
                "SELECT item_id FROM items WHERE category_code = ANY(%s)",
                (categories,),
            )
        elif exclude_categories:
            cur.execute(
                "SELECT item_id FROM items WHERE category_code != ALL(%s)",
                (exclude_categories,),
            )
        else:
            cur.execute("SELECT item_id FROM items")
        rows = cur.fetchall()
    if not rows:
        cat_str = ", ".join(categories) if categories else "전체"
        raise RuntimeError(f"items 테이블이 비어있습니다 (카테고리: {cat_str}).")
    return [r[0] for r in rows]


def create_session(conn, params: dict) -> int:
    """simulation_sessions INSERT → session_id 반환 (pg_notify 자동 발생)"""
    name = f"sim_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}"
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO simulation_sessions (name, params) VALUES (%s, %s) RETURNING session_id",
            (name, json.dumps(params)),
        )
        session_id = cur.fetchone()[0]
    conn.commit()
    return session_id


def create_order(conn, session_id: int, item_ids: list[int], max_items: int, seq: int, fixed: bool = False):
    """
    주문 1건 생성: orders INSERT + order_lines INSERT (1~max_items 라인)
    fixed=True 이면 item_ids 전체를 그대로 사용 (랜덤 샘플링 없음).
    pg_notify('new_order') 트리거가 자동으로 FMS 서버에 알림.
    """
    order_number = f"ORD-{datetime.now(timezone.utc).strftime('%Y%m%d')}-S{session_id}-{seq:04d}"
    if fixed:
        selected_items = item_ids
    else:
        line_count = random.randint(1, max_items)
        selected_items = random.sample(item_ids, min(line_count, len(item_ids)))

    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO orders (session_id, order_number, priority) "
            "VALUES (%s, %s, %s) RETURNING order_id",
            (session_id, order_number, random.choice([0, 0, 0, 1])),  # 25% 확률 긴급
        )
        order_id = cur.fetchone()[0]

        lines = [
            (order_id, item_id, random.randint(1, 3))
            for item_id in selected_items
        ]
        psycopg2.extras.execute_values(
            cur,
            "INSERT INTO order_lines (order_id, item_id, quantity) VALUES %s",
            lines,
        )
    conn.commit()


def wait_for_completion(conn, session_id: int, timeout_sec: int) -> bool:
    """PENDING/PROCESSING 주문이 0이 될 때까지 polling"""
    print(f"\n[WAIT] 주문 처리 완료 대기 (타임아웃: {timeout_sec}초)...")
    start = time.time()

    while time.time() - start < timeout_sec:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT COUNT(*) FROM orders "
                "WHERE session_id = %s AND status IN ('PENDING', 'PROCESSING')",
                (session_id,),
            )
            remaining = cur.fetchone()[0]

        if remaining == 0:
            print("[DONE] 모든 주문 처리 완료!")
            return True

        elapsed = int(time.time() - start)
        print(f"  ... 남은 주문: {remaining}건 (경과: {elapsed}초)")
        time.sleep(POLL_INTERVAL_SEC)

    print(f"[TIMEOUT] {timeout_sec}초 초과, 미처리 주문 남아있음")
    return False


def build_result_summary(conn, session_id: int) -> dict:
    """세션 결과 요약 JSONB 생성"""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT COUNT(*), "
            "  COUNT(*) FILTER (WHERE status = 'FULFILLED'), "
            "  COUNT(*) FILTER (WHERE status = 'CANCELLED'), "
            "  AVG(EXTRACT(EPOCH FROM (fulfilled_at - created_at))) "
            "    FILTER (WHERE fulfilled_at IS NOT NULL) "
            "FROM orders WHERE session_id = %s",
            (session_id,),
        )
        total, fulfilled, cancelled, avg_fulfill = cur.fetchone()

        cur.execute(
            "SELECT COUNT(*), "
            "  COUNT(*) FILTER (WHERE status = 'COMPLETED'), "
            "  COUNT(*) FILTER (WHERE status = 'FAILED') "
            "FROM missions WHERE session_id = %s",
            (session_id,),
        )
        m_total, m_completed, m_failed = cur.fetchone()

    return {
        "total_orders": total or 0,
        "fulfilled_orders": fulfilled or 0,
        "cancelled_orders": cancelled or 0,
        "avg_fulfillment_sec": round(avg_fulfill, 2) if avg_fulfill else None,
        "total_missions": m_total or 0,
        "completed_missions": m_completed or 0,
        "failed_missions": m_failed or 0,
    }


def finish_session(conn, session_id: int, result_summary: dict):
    """세션 상태를 COMPLETED로 변경 (pg_notify('end_session') 자동 발생)"""
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE simulation_sessions "
            "SET status = 'COMPLETED', finished_at = NOW(), result_summary = %s "
            "WHERE session_id = %s",
            (json.dumps(result_summary), session_id),
        )
    conn.commit()


# ── 메인 ────────────────────────────────────────────

def main():
    global _conn, _session_id

    print()
    print("=" * 50)
    print("  FMS 시뮬레이션 (자동 모드)")
    print(f"  로봇 {ROBOT_COUNT}대 / 첫 주문(F) + {ORDER_COUNT}건 ({ORDER_INTERVAL_SEC}초 간격)")
    print(f"  첫 주문: F 카테고리 선반 {FIRST_ORDER_SHELVES}")
    print("=" * 50)

    # ── 1. 사전 검증 ──
    print("\n[CHECK] DB 연결 확인...")
    if not check_db():
        print("  → DB가 실행 중인지 확인하세요. (docker compose up -d db)")
        sys.exit(1)
    print("  OK")

    print("[CHECK] FMS 서버 연결 확인...")
    if not check_fms():
        print("  → FMS 서버가 실행 중인지 확인하세요. (cargo run)")
        sys.exit(1)
    print("  OK")

    params = {
        "order_count": ORDER_COUNT,
        "max_items_per_order": MAX_ITEMS_PER_ORDER,
        "robot_count": ROBOT_COUNT,
    }

    # ── 2. DB 연결 + items 로드 ──
    _conn = psycopg2.connect(DB_DSN)
    try:
        item_ids = load_item_ids(_conn, exclude_categories=["F"])
        print(f"\n[DATA] items 테이블에서 {len(item_ids)}개 상품 로드 완료 (F 카테고리 제외)")

        # 첫 번째 주문용 아이템 (F 카테고리 선반 3, 5번 고정)
        first_order_items = get_first_order_items(_conn)
        print(f"[DATA] 첫 주문 아이템: {first_order_items} (F 선반 {FIRST_ORDER_SHELVES})")

        # ── 3. 세션 생성 ──
        _session_id = create_session(_conn, params)
        print(f"\n[SESSION] 세션 생성: session_id={_session_id}")

        # ── 4. 첫 주문 (F 카테고리 고정) 먼저 투입 ──
        print(f"\n[ORDER] 첫 주문 생성 (F 선반 {FIRST_ORDER_SHELVES})...")
        create_order(_conn, _session_id, first_order_items, len(first_order_items), 1, fixed=True)
        print(f"  1번 주문 생성 완료 (F 카테고리 고정)")

        # ── 5. 나머지 주문 순차 투입 (6초 간격) ──
        total = ORDER_COUNT + 1  # 첫 주문 포함 총 건수
        print(f"\n[ORDER] 나머지 {ORDER_COUNT}건 순차 생성 ({ORDER_INTERVAL_SEC}초 간격)...")

        for seq in range(2, total + 1):
            time.sleep(ORDER_INTERVAL_SEC)
            create_order(_conn, _session_id, item_ids, MAX_ITEMS_PER_ORDER, seq)
            print(f"  {seq - 1}/{ORDER_COUNT}건 생성됨")

        print(f"[ORDER] 주문 생성 완료: 총 {total}건 (첫 주문 + {ORDER_COUNT}건)")

        # ── 5. 완료 대기 ──
        timeout_sec = 600  # 10분
        completed = wait_for_completion(_conn, _session_id, timeout_sec)

        # ── 6. 세션 종료 ──
        summary = build_result_summary(_conn, _session_id)
        if completed:
            finish_session(_conn, _session_id, summary)
            print(f"\n[SESSION] 세션 {_session_id} COMPLETED")
        else:
            with _conn.cursor() as cur:
                cur.execute(
                    "UPDATE simulation_sessions "
                    "SET status = 'ABORTED', finished_at = NOW(), result_summary = %s "
                    "WHERE session_id = %s",
                    (json.dumps(summary), _session_id),
                )
            _conn.commit()
            print(f"\n[SESSION] 세션 {_session_id} ABORTED (타임아웃)")

        print(f"\n[RESULT]")
        print(json.dumps(summary, indent=2, ensure_ascii=False))

        _session_id = None

    except Exception as e:
        print(f"\n[ERROR] 예외 발생: {e}")
        abort_session()
        raise
    finally:
        _conn.close()
        _conn = None


if __name__ == "__main__":
    main()
