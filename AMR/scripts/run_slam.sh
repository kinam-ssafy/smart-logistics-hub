#!/bin/bash
# =============================================================================
# GiraffeBot Agent — SLAM 매핑 모드 실행
# Usage: bash scripts/run_slam.sh
# =============================================================================
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

source /opt/ros/humble/setup.bash
source "$PROJECT_DIR/ros2_ws/install/setup.bash"

echo "=== GiraffeBot SLAM Mapping ==="
echo "  Save map: bash scripts/save_map.sh [map_name]"
echo "================================"

ros2 launch giraffe_bot_slam slam_launch.py
