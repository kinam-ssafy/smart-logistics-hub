#!/bin/bash
# =============================================================================
# SLAM 맵 저장
# Usage: bash scripts/save_map.sh [map_name]
# =============================================================================
MAP_NAME=${1:-logistic_center_DT}

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
MAP_DIR="$PROJECT_DIR/maps"

source /opt/ros/humble/setup.bash

echo "Saving map as: $MAP_DIR/$MAP_NAME"
ros2 run nav2_map_server map_saver_cli -f "$MAP_DIR/$MAP_NAME" --ros-args -p save_map_timeout:=10000
echo "Map saved to: $MAP_DIR/"
ls -la "$MAP_DIR/$MAP_NAME".*
