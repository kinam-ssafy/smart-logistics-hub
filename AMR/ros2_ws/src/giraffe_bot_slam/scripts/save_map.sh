#!/bin/bash
# save_map.sh — SLAM 맵 저장 스크립트
set -e

MAP_DIR="$HOME/maps"
MAP_NAME="${1:-giraffe_map}"

if [[ "$MAP_NAME" != /* ]]; then
    mkdir -p "$MAP_DIR"
    MAP_PATH="$MAP_DIR/$MAP_NAME"
else
    MAP_PATH="$MAP_NAME"
    mkdir -p "$(dirname "$MAP_PATH")"
fi

echo "============================================"
echo " Giraffe Bot — SLAM 맵 저장"
echo " 저장 경로: ${MAP_PATH}"
echo "============================================"

echo "[1/2] slam_toolbox 직렬화..."
ros2 service call /slam_toolbox/serialize_map slam_toolbox/srv/SerializePoseGraph \
    "{filename: '${MAP_PATH}'}" 2>/dev/null && \
    echo "  ✓ 완료: ${MAP_PATH}.posegraph / .data" || \
    echo "  ✗ 실패"

echo "[2/2] OccupancyGrid 저장..."
ros2 run nav2_map_server map_saver_cli -f "${MAP_PATH}" --ros-args \
    -p save_map_timeout:=10.0 2>/dev/null && \
    echo "  ✓ 완료: ${MAP_PATH}.pgm + .yaml" || \
    echo "  ✗ 실패"

echo "============================================"
echo " 저장된 파일:"
ls -la "${MAP_PATH}"* 2>/dev/null || echo "  (없음)"
echo "============================================"
