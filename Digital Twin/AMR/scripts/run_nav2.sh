#!/bin/bash
# =============================================================================
# GiraffeBot Agent — Nav2 + FMS Bridge 실행
# Usage: bash scripts/run_nav2.sh [robot_namespace] [cart_id] [fms_server]
# =============================================================================
ROBOT_NS=${1:-robot_01}
CART_ID=${2:-1}
FMS_SERVER=${3:-localhost:50051}

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
MAP_FILE="$PROJECT_DIR/maps/logistic_center_DT.yaml"

source /opt/ros/humble/setup.bash
source "$PROJECT_DIR/ros2_ws/install/setup.bash"

echo "=== GiraffeBot Nav2 Agent ==="
echo "  Robot: $ROBOT_NS (cart_id=$CART_ID)"
echo "  FMS:   $FMS_SERVER"
echo "  Map:   $MAP_FILE"
echo "=============================="

ros2 launch giraffe_nav2 giraffe_nav2.launch.py \
    map:="$MAP_FILE" \
    robot_namespace:="$ROBOT_NS" \
    cart_id:="$CART_ID" \
    fms_server:="$FMS_SERVER" \
    use_rviz:=true
