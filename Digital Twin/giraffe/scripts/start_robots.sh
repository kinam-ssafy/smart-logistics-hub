#!/usr/bin/env bash
# =============================================================================
# 멀티 로봇 파이프라인 실행 스크립트
# =============================================================================
# 사용법: ./scripts/start_robots.sh <로봇대수> [옵션]
# 예:     ./scripts/start_robots.sh 5
#         ./scripts/start_robots.sh 3 --rviz        # 첫 번째 로봇에 RViz 활성화
#         ./scripts/start_robots.sh 1 --nav2-only    # Nav2만 실행 (giraffe_robot 제외)
#         ./scripts/start_robots.sh 1 --no-arm       # 팔 제어 노드 제외
#
# 실행 순서:
#   1. ROS-TCP-Endpoint (Unity ↔ ROS2 브릿지, 1개)
#   2. Nav2 스택 (로봇별 네임스페이스, robot_01 ~ robot_N)
#   2.5. AMCL 초기 위치 설정 (로봇별 충전 구역 좌표)
#   3. giraffe_robot (FMS gRPC 연동, cart_id 1 ~ N)
#   4. tote_align_node + logistics_task_sequencer (로봇별)
#
# 네임스페이스 형식: robot_01, robot_02, ... robot_50
#   - Unity GiraffeBotSensorManager.robotNamespace 와 일치
#   - Nav2 launch robot_namespace 인자와 일치
#   - giraffe_robot --ros-args -r __ns:=/robot_XX 와 일치
# =============================================================================

set -e

N=${1:-1}
ENABLE_RVIZ=false
NAV2_ONLY=false
NO_ARM=false
LOG_LEVEL="warn"   # 기본 로그 레벨 (warn: WARN/ERROR만 출력)
export RCUTILS_LOG_MIN_SEVERITY=WARN  # ROS2 전역 로그 레벨

# 옵션 파싱
shift || true
for arg in "$@"; do
    case $arg in
        --rviz)      ENABLE_RVIZ=true ;;
        --nav2-only) NAV2_ONLY=true ;;
        --no-arm)    NO_ARM=true ;;
        --verbose)   LOG_LEVEL="info"; export RCUTILS_LOG_MIN_SEVERITY=INFO ;;
    esac
done

if [[ $N -lt 1 || $N -gt 50 ]]; then
    echo "ERROR: 로봇 대수는 1~50 사이여야 합니다. (입력값: $N)"
    exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PACKAGE_DIR="$(dirname "$SCRIPT_DIR")"

# .env 환경변수 로드
if [[ -f "$PACKAGE_DIR/.env" ]]; then
    set -a
    source "$PACKAGE_DIR/.env"
    set +a
    echo "  .env 로드 완료: $PACKAGE_DIR/.env"
else
    echo "WARNING: .env 파일이 없습니다 ($PACKAGE_DIR/.env)"
fi

# ROS2 환경 소싱
source /opt/ros/humble/setup.bash
source ~/ros2_ws/install/setup.bash 2>/dev/null || true

PIDS=()

CLEANING=false
cleanup() {
    if $CLEANING; then return; fi
    CLEANING=true
    echo ""
    echo "=== 종료 중 ==="
    # 추가 시그널 무시
    trap '' SIGINT SIGTERM
    # 모든 자식 프로세스에 SIGTERM 전송
    for pid in "${PIDS[@]}"; do
        kill -TERM "$pid" 2>/dev/null
    done
    # 잠시 대기 후 남은 프로세스 강제 종료
    sleep 2
    for pid in "${PIDS[@]}"; do
        kill -9 "$pid" 2>/dev/null
    done
    wait 2>/dev/null
    echo "=== 전체 종료 완료 ==="
    exit 0
}
trap cleanup SIGINT SIGTERM

echo "============================================="
echo "  멀티 로봇 파이프라인 시작 ($N 대)"
echo "  네임스페이스: robot_01 ~ robot_$(printf '%02d' $N)"
echo "============================================="

# -----------------------------------------------------------------
# 1. ROS-TCP-Endpoint (Unity ↔ ROS2 브릿지)
# -----------------------------------------------------------------
echo ""
echo "[1/3] ROS-TCP-Endpoint 시작..."
ros2 run ros_tcp_endpoint default_server_endpoint \
    --ros-args -p ROS_IP:=0.0.0.0 &
PIDS+=($!)
echo "  PID: ${PIDS[-1]}"
sleep 2  # endpoint 초기화 대기

# -----------------------------------------------------------------
# 2. Nav2 스택 — 비활성화 (Unity 직접 이동 방식으로 전환)
# -----------------------------------------------------------------
# Nav2를 제거하고 Unity WaypointNavigator로 직접 이동하므로
# Nav2 launch, AMCL 초기 위치 설정 모두 불필요.
# 롤백 시 이 블록의 주석을 해제하면 됨.
# -----------------------------------------------------------------
#
# echo ""
# WAVE_SIZE=5
# echo "[2/3] Nav2 스택 시작 ($N 대, 웨이브 ${WAVE_SIZE}대씩)..."
#
# for i in $(seq 1 $N); do
#     NS=$(printf 'robot_%02d' $i)
#     RVIZ_FLAG="false"
#     if [[ $i -eq 1 && "$ENABLE_RVIZ" == "true" ]]; then
#         RVIZ_FLAG="true"
#     fi
#
#     echo "  Nav2 [$NS] 시작 (use_rviz=$RVIZ_FLAG)..."
#     ros2 launch giraffe_nav2 giraffe_nav2.launch.py \
#         robot_namespace:=$NS \
#         use_rviz:=$RVIZ_FLAG &
#     PIDS+=($!)
#     echo "    PID: ${PIDS[-1]}"
#
#     # 웨이브 단위로만 대기 (OS 부하 분산)
#     if (( i % WAVE_SIZE == 0 )); then
#         echo "  --- 웨이브 $(( i / WAVE_SIZE )) 완료, 안정화 대기 (5초) ---"
#         sleep 5
#     fi
# done
# # 마지막 웨이브 잔여분 안정화
# if (( N % WAVE_SIZE != 0 )); then
#     sleep 5
# fi
#
# # -----------------------------------------------------------------
# # 2.5. AMCL 초기 위치 설정 (충전 구역 좌표, 병렬 실행)
# # -----------------------------------------------------------------
# echo ""
# echo "[2.5/3] AMCL 초기 위치 설정 ($N 대, 병렬)..."
#
# POSE_PIDS=()
# for i in $(seq 1 $N); do
#     NS=$(printf 'robot_%02d' $i)
#     echo "  initial_pose [$NS] cart_id=$i 설정 중..."
#     ros2 run giraffe_nav2 initial_pose_setter -- --ns $NS --cart-id $i &
#     POSE_PIDS+=($!)
# done
# # 전체 initial_pose 완료 대기
# for pid in "${POSE_PIDS[@]}"; do
#     wait "$pid" 2>/dev/null || true
# done
# echo "  초기 위치 설정 완료"

# -----------------------------------------------------------------
# 3. giraffe_robot (FMS gRPC 연동)
# -----------------------------------------------------------------
if [[ "$NAV2_ONLY" == "false" ]]; then
    echo ""
    echo "[3/3] giraffe_robot 시작 ($N 대)..."

    for i in $(seq 1 $N); do
        NS=$(printf 'robot_%02d' $i)

        cd "$PACKAGE_DIR" && python3 -m giraffe_robot.main \
            --ros-args \
            -r __ns:=/$NS \
            -p cart_id:=$i \
            --log-level $LOG_LEVEL \
            &
        PIDS+=($!)
        echo "  giraffe_robot [$NS] cart_id=$i (PID: ${PIDS[-1]})"
    done
else
    echo ""
    echo "[3/3] --nav2-only 모드: giraffe_robot 건너뜀"
fi

# -----------------------------------------------------------------
# 3.5. collision_monitor (단일 인스턴스, Edge 기반 충돌 감시)
# -----------------------------------------------------------------
if [[ "$NAV2_ONLY" == "false" ]]; then
    GRAPH_PATH="$PACKAGE_DIR/../FMS/server/data/ros_graph.json"
    echo ""
    echo "[3.5] collision_monitor 시작 (graph=$GRAPH_PATH)..."
    cd "$PACKAGE_DIR" && python3 -m giraffe_robot.collision.monitor \
        --ros-args \
        -p robot_count:=$N \
        -p graph_path:="$GRAPH_PATH" \
        --log-level $LOG_LEVEL \
        &
    PIDS+=($!)
    echo "  collision_monitor (PID: ${PIDS[-1]})"
fi

# -----------------------------------------------------------------
# 4. 팔 제어 노드: tote_align + logistics_task_sequencer (로봇별)
# -----------------------------------------------------------------
if [[ "$NAV2_ONLY" == "false" && "$NO_ARM" == "false" ]]; then
    echo ""
    echo "[4] 팔 제어 노드 시작 ($N 대)..."

    for i in $(seq 1 $N); do
        NS=$(printf 'robot_%02d' $i)

        python3 "$PACKAGE_DIR/giraffe_robot/ros/tote_align_node.py" \
            --ros-args -p robot_namespace:=$NS --log-level $LOG_LEVEL &
        PIDS+=($!)
        echo "  tote_align [$NS] (PID: ${PIDS[-1]})"

        python3 "$PACKAGE_DIR/giraffe_robot/ros/logistics_task_sequencer.py" \
            --ros-args -p robot_namespace:=$NS --log-level $LOG_LEVEL &
        PIDS+=($!)
        echo "  sequencer  [$NS] (PID: ${PIDS[-1]})"
    done
else
    echo ""
    echo "[4] 팔 제어 노드 건너뜀 (--nav2-only 또는 --no-arm)"
fi

echo ""
echo "============================================="
echo "  전체 $N 대 기동 완료"
echo "  Ctrl+C 로 전체 종료"
echo "============================================="
echo ""
echo "  토픽 확인: ros2 topic list | grep robot_"
echo "  노드 확인: ros2 node list | grep robot_"
echo ""

# 모든 프로세스 대기
wait "${PIDS[@]}"
