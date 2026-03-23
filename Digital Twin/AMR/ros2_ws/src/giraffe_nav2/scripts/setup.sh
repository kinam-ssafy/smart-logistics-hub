#!/bin/bash
# =============================================================================
# GiraffeBot Nav2 + FMS Bridge — 설치 및 실행 가이드
# =============================================================================

set -e

echo "================================================"
echo " GiraffeBot Nav2 Setup Script"
echo "================================================"

# ---------------------------------------------------------
# 1. Nav2 패키지 설치
# ---------------------------------------------------------
echo ""
echo "[1/5] Installing Nav2 packages..."
sudo apt update
sudo apt install -y \
    ros-humble-nav2-bringup \
    ros-humble-nav2-map-server \
    ros-humble-nav2-amcl \
    ros-humble-nav2-controller \
    ros-humble-nav2-planner \
    ros-humble-nav2-behaviors \
    ros-humble-nav2-bt-navigator \
    ros-humble-nav2-velocity-smoother \
    ros-humble-nav2-lifecycle-manager \
    ros-humble-nav2-msgs \
    ros-humble-dwb-critics \
    ros-humble-nav2-navfn-planner

# ---------------------------------------------------------
# 2. Python gRPC 도구 설치
# ---------------------------------------------------------
echo ""
echo "[2/5] Installing gRPC tools..."
pip3 install grpcio grpcio-tools protobuf

# ---------------------------------------------------------
# 3. Proto 파일 컴파일
# ---------------------------------------------------------
echo ""
echo "[3/5] Generating gRPC Python code..."
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PKG_DIR="$(dirname "$SCRIPT_DIR")"

mkdir -p "$PKG_DIR/proto_gen"
touch "$PKG_DIR/proto_gen/__init__.py"

python3 -m grpc_tools.protoc \
    -I "$PKG_DIR/proto" \
    --python_out="$PKG_DIR/proto_gen" \
    --grpc_python_out="$PKG_DIR/proto_gen" \
    "$PKG_DIR/proto/fms.proto"

echo "  Generated: proto_gen/fms_pb2.py"
echo "  Generated: proto_gen/fms_pb2_grpc.py"

# ---------------------------------------------------------
# 4. 실행 권한 부여
# ---------------------------------------------------------
echo ""
echo "[4/5] Setting execute permissions..."
chmod +x "$PKG_DIR/scripts/fms_nav2_bridge.py"
chmod +x "$PKG_DIR/scripts/nav2_goal_test.py"
chmod +x "$PKG_DIR/scripts/initial_pose_setter.py"

# ---------------------------------------------------------
# 5. ROS2 패키지 빌드
# ---------------------------------------------------------
echo ""
echo "[5/5] Building ROS2 package..."
cd ~/ros2_ws  # 워크스페이스 경로에 맞게 수정
# 심볼릭 링크가 없으면 생성
if [ ! -L "src/giraffe_nav2" ]; then
    ln -sf "$PKG_DIR" src/giraffe_nav2
fi
colcon build --packages-select giraffe_nav2 --symlink-install
source install/setup.bash

echo ""
echo "================================================"
echo " Setup Complete!"
echo "================================================"
echo ""
echo "다음 단계:"
echo "  1. Unity 시뮬레이션 시작 (ROS-TCP-Endpoint 연결 확인)"
echo "  2. 초기 위치 설정:"
echo "     ros2 run giraffe_nav2 initial_pose_setter -- --x 0 --y 0 --yaw 0"
echo "  3. Nav2 + FMS 브릿지 시작:"
echo "     ros2 launch giraffe_nav2 giraffe_nav2.launch.py \\"
echo "       map:=\$HOME/maps/giraffe_map.yaml \\"
echo "       fms_server:=localhost:50051"
echo ""
echo "테스트 (FMS 없이):"
echo "  ros2 run giraffe_nav2 nav2_goal_test -- --x 5.0 --y 3.0"
echo "  ros2 run giraffe_nav2 nav2_goal_test -- --waypoints '1,2;3,4;5,1'"
echo ""
