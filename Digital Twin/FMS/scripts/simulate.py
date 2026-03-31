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


# ── 대화형 입력 ──────────────────────────────────────

def ask_int(prompt: str, default: int) -> int:
    raw = input(f"  {prompt} [{default}]: ").strip()
    if not raw:
        return default
    try:
        value = int(raw)
        if value <= 0:
            print(f"    0 이하 불가, 기본값 {default} 사용")
            return default
        return value
    except ValueError:
        print(f"    숫자가 아님, 기본값 {default} 사용")
        return default


def confirm(params: dict) -> bool:
    total = params["order_rate"] * params["duration_minutes"]
    print()
    print("─" * 40)
    print(f"  분당 주문 수      : {params['order_rate']}")
    print(f"  주문당 최대 품목  : {params['max_items_per_order']}")
    print(f"  시뮬레이션 시간   : {params['duration_minutes']}분")
    print(f"  참여 카트 수      : {params['robot_count']}")
    print(f"  → 총 주문 수      : {total}건")
    print("─" * 40)
    ans = input("  이 설정으로 시작할까요? (Y/n): ").strip().lower()
    return ans in ("", "y", "yes")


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


def ask_first_order_shelf(conn) -> list[int] | None:
    """보라색 토트(F 카테고리) 선반 두 개 선택 — 각 선반에서 item_id 1개씩 반환.
    Enter 건너뛰면 None 반환 (랜덤 처리)."""
    shelf_items = load_shelf_items(conn, "F")
    if not shelf_items:
        return None

    shelf_nums = sorted(shelf_items.keys())
    print("\n[첫 번째 주문] 보라색 토트(F) 선반 2개를 선택하세요. (Enter = 랜덤)")
    for i, sn in enumerate(shelf_nums, 1):
        print(f"  {i:2d}. F-{sn:02d}")

    def pick_shelf(label: str, exclude: int | None = None) -> int | None:
        while True:
            raw = input(f"  {label} 번호 입력 (1~{len(shelf_nums)}, Enter=랜덤): ").strip()
            if not raw:
                return None
            try:
                idx = int(raw) - 1
                if not (0 <= idx < len(shelf_nums)):
                    print("  범위 초과, 다시 입력하세요.")
                    continue
                chosen = shelf_nums[idx]
                if chosen == exclude:
                    print("  첫 번째와 같은 선반입니다. 다른 번호를 입력하세요.")
                    continue
                return chosen
            except ValueError:
                print("  숫자가 아닙니다. 다시 입력하세요.")

    shelf1 = pick_shelf("첫 번째 피킹 선반")
    if shelf1 is None:
        return None
    print(f"  → F-{shelf1:02d} 선택됨")

    shelf2 = pick_shelf("두 번째 피킹 선반", exclude=shelf1)
    if shelf2 is None:
        return None
    print(f"  → F-{shelf2:02d} 선택됨")

    # 각 선반에서 item_id 1개씩 선택
    item1 = random.choice(shelf_items[shelf1])
    item2 = random.choice(shelf_items[shelf2])
    return [item1, item2]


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
    print("  FMS 시뮬레이션")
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

    # ── 2. 파라미터 입력 ──
    print("\n[설정] 시뮬레이션 파라미터를 입력하세요. (Enter = 기본값)")
    params = {
        "order_rate": ask_int("분당 주문 수", 10),
        "max_items_per_order": ask_int("주문당 최대 품목 수", 5),
        "duration_minutes": ask_int("시뮬레이션 시간(분)", 30),
        "robot_count": ask_int("참여 카트 수", 50),
    }

    if not confirm(params):
        print("취소되었습니다.")
        sys.exit(0)

    order_rate = params["order_rate"]
    max_items = params["max_items_per_order"]
    duration = params["duration_minutes"]
    interval = 60.0 / order_rate  # 주문 간 대기 시간 (초)

    # ── 3. DB 연결 + items 로드 ──
    _conn = psycopg2.connect(DB_DSN)
    try:
        item_ids = load_item_ids(_conn, exclude_categories=["F"])
        print(f"\n[DATA] items 테이블에서 {len(item_ids)}개 상품 로드 완료 (F 카테고리 제외)")

        # 첫 번째 주문용 선반 선택 (보라색 토트 F)
        first_order_items = ask_first_order_shelf(_conn)

        # ── 4. 세션 생성 ──
        _session_id = create_session(_conn, params)
        print(f"[SESSION] 세션 생성: session_id={_session_id}")
        print(f"  → pg_notify('new_session', '{_session_id}') 발생")

        # ── 5. 주문 생성 루프 ──
        total_orders = order_rate * duration
        print(f"\n[ORDER] 주문 생성 시작 (총 {total_orders}건, 간격 {interval:.1f}초)")

        for seq in range(1, total_orders + 1):
            if seq == 1 and first_order_items:
                # 첫 주문: 지정된 2개 아이템 고정
                create_order(_conn, _session_id, first_order_items, len(first_order_items), seq, fixed=True)
            else:
                create_order(_conn, _session_id, item_ids, max_items, seq)

            if seq % 10 == 0 or seq == total_orders:
                print(f"  {seq}/{total_orders}건 생성됨")

            if seq < total_orders:
                time.sleep(interval)

        print(f"[ORDER] 주문 생성 완료: {total_orders}건")

        # ── 6. 완료 대기 ──
        timeout_sec = duration * 60 * 2  # duration의 2배
        completed = wait_for_completion(_conn, _session_id, timeout_sec)

        # ── 7. 세션 종료 ──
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

        # 결과 출력
        print(f"\n[RESULT]")
        print(json.dumps(summary, indent=2, ensure_ascii=False))

        _session_id = None  # signal_handler 중복 방지

    except Exception as e:
        print(f"\n[ERROR] 예외 발생: {e}")
        abort_session()
        raise
    finally:
        _conn.close()
        _conn = None


if __name__ == "__main__":
    main()
