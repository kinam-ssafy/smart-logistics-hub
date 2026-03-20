"""
FMS proto enum 값을 Python IntEnum으로 정의.
proto 명세(fms.proto)와 1:1 대응되며, 코드 전역에서 이 값을 사용합니다.
proto가 변경되면 이 파일만 수정하면 됩니다.
"""

from enum import IntEnum


class CartState(IntEnum):
    UNSPECIFIED = 0  # 기본값 (사용 금지)
    IDLE        = 1  # 대기 중 (명령 수신 대기)
    MOVING      = 2  # 정상 경로 주행 중
    AVOIDING    = 3  # 장애물 감지 후 회피 주행 중
    WORKING     = 4  # 정지 후 작업 중 (리프트, Tote 등)
    CHARGING    = 5  # 충전 중
    ERROR       = 6  # 시스템/센서 에러


class ActionType(IntEnum):
    NONE         = 0  # 단순 이동 (통과 지점)
    PICKUP       = 1  # 적재 (Tote 집어 들기)
    DROPOFF      = 2  # 반출 (Tote 내려놓기)
    CHARGE       = 3  # 충전소 도킹 및 충전
    HUMAN_ASSIST = 4  # 휴먼 에러 처리 구역 이동 및 대기
    RESTOCK      = 5  # 재고 보충 (Tote를 선반에 밀어 넣기)


class ActionResult(IntEnum):
    UNKNOWN        = 0  # 결과 미확인
    SUCCESS        = 1  # 성공
    FAILED_GENERIC = 2  # 일반 실패 (원인 불명)
    PICKUP_FAILED  = 3  # 집기 실패 (Tote 없음 or 불일치)
    PATH_BLOCKED   = 4  # 경로 막힘 (회피 불가)


class CommandType(IntEnum):
    CMD_MISSION = 0  # 일반 미션 지시
    CMD_ESTOP   = 1  # 긴급 정지 (즉시 멈춤)
    CMD_RESUME  = 2  # 정지 해제 및 미션 재개
