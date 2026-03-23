#!/bin/bash
# =============================================================================
# GiraffeBot Agent — 의존성 설치 + ROS2 워크스페이스 빌드
# =============================================================================
set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
WS_DIR="$PROJECT_DIR/ros2_ws"

echo "=== GiraffeBot Agent Setup ==="
echo "  Project: $PROJECT_DIR"
echo "  ROS2 WS: $WS_DIR"

# 1. ROS2 Humble 확인
if [ ! -f /opt/ros/humble/setup.bash ]; then
    echo "[ERROR] ROS2 Humble not found. Install it first."
    exit 1
fi
source /opt/ros/humble/setup.bash

# 2. 시스템 의존성 설치
echo "[1/3] Installing system dependencies..."
sudo apt-get update -qq
sudo apt-get install -y -qq \
    ros-humble-nav2-bringup \
    ros-humble-slam-toolbox \
    ros-humble-navigation2 \
    ros-humble-nav2-amcl \
    ros-humble-pointcloud-to-laserscan \
    python3-grpcio \
    python3-grpcio-tools \
    python3-pip

# 3. Proto 컴파일 (FMS gRPC)
echo "[2/3] Compiling proto files..."
PROTO_DIR="$WS_DIR/src/giraffe_nav2/proto"
PROTO_GEN_DIR="$WS_DIR/src/giraffe_nav2/proto_gen"
mkdir -p "$PROTO_GEN_DIR"
python3 -m grpc_tools.protoc \
    -I"$PROTO_DIR" \
    --python_out="$PROTO_GEN_DIR" \
    --grpc_python_out="$PROTO_GEN_DIR" \
    "$PROTO_DIR/fms.proto"
touch "$PROTO_GEN_DIR/__init__.py"
echo "  Proto compiled to: $PROTO_GEN_DIR"

# 4. ROS2 워크스페이스 빌드
echo "[3/3] Building ROS2 workspace..."
cd "$WS_DIR"
colcon build --symlink-install
source "$WS_DIR/install/setup.bash"

echo ""
echo "=== Setup Complete ==="
echo "  Run: bash scripts/run_nav2.sh [robot_namespace] [cart_id]"
