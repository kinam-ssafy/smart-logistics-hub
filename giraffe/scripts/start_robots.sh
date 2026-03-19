#!/usr/bin/env bash
# 사용법: ./scripts/start_robots.sh <로봇대수>
# 예:     ./scripts/start_robots.sh 10
#
# cart_id : int32 (fms.proto CartStatus.cart_id / MissionCommand.cart_id 동일)
# 범위    : 1 ~ N (최대 50)

set -e

N=${1:-1}

if [[ $N -lt 1 || $N -gt 50 ]]; then
    echo "ERROR: 로봇 대수는 1~50 사이여야 합니다. (입력값: $N)"
    exit 1
fi

echo "로봇 $N 대 기동 시작 (cart_id: 1 ~ $N)"

PIDS=()

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PACKAGE_DIR="$(dirname "$SCRIPT_DIR")"

for i in $(seq 1 $N); do
    cd "$PACKAGE_DIR" && python3 -m giraffe_robot.main \
        --ros-args \
        -r __ns:=/robot_$i \
        -p cart_id:=$i \
        &
    PIDS+=($!)
    echo "  robot_$i 기동 (PID: ${PIDS[-1]})"
done

echo "전체 $N 대 기동 완료"

# Ctrl+C 시 전체 종료
trap 'echo "종료 중..."; kill "${PIDS[@]}" 2>/dev/null; exit 0' SIGINT SIGTERM

wait "${PIDS[@]}"
