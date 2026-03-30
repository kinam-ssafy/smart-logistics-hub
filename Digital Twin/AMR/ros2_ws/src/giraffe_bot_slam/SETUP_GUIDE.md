# Giraffe Bot SLAM Mapping — 설정 및 실행 가이드

## 아키텍처 개요

```
Unity (Windows)                    WSL2 (Ubuntu 22.04, ROS2 Humble)
┌─────────────────┐               ┌──────────────────────────────────────────┐
│ Giraffe Bot     │  TCP :10000   │                                          │
│  ├ LiDAR 2D×2   ├──────────────►│  ros_tcp_endpoint                        │
│  ├ LiDAR 3D×2   │               │       │                                  │
│  └ TF (50Hz)    │               │       ▼                                  │
│                  │               │  /robot_01/lidar2d_f/scan                │
│  (odom 없음!)   │               │  /robot_01/lidar2d_r/scan                │
└─────────────────┘               │  /tf                                     │
                                   │       │                                  │
                                   │       ▼                                  │
                                   │  fake_odom_publisher                     │
                                   │   (odom → base_link TF, identity)       │
                                   │       │                                  │
                                   │       ▼                                  │
                                   │  slam_toolbox (async)                    │
                                   │   ├ map → odom TF (보정)                │
                                   │   └ /map (OccupancyGrid)                │
                                   │       │                                  │
                                   │       ▼                                  │
                                   │  RViz2 (시각화)                          │
                                   └──────────────────────────────────────────┘
```

**TF 트리 (최종):**
```
map  (slam_toolbox 발행)
 └── odom  (fake_odom_publisher 발행)
      └── robot_01/base_link  (fake_odom_publisher 발행, identity)
           ├── robot_01/lidar2d_f_link  (Unity 발행)
           ├── robot_01/lidar2d_r_link  (Unity 발행)
           ├── robot_01/lidar3d_fl_link (Unity 발행)
           └── robot_01/lidar3d_rr_link (Unity 발행)
```

---

## 1단계: ROS2 패키지 설치

```bash
# WSL2 터미널에서 실행
sudo apt update

# 핵심 패키지
sudo apt install -y \
  ros-humble-slam-toolbox \
  ros-humble-nav2-map-server \
  ros-humble-nav2-lifecycle-manager \
  ros-humble-pointcloud-to-laserscan \
  ros-humble-tf2-tools \
  ros-humble-rviz2

# (선택) Cartographer — 대안으로 사용할 경우
# sudo apt install -y ros-humble-cartographer-ros
```

---

## 2단계: 패키지 빌드

```bash
# 패키지를 워크스페이스에 복사
cp -r giraffe_bot_slam ~/ros2_ws/src/

# 빌드
cd ~/ros2_ws
source /opt/ros/humble/setup.bash
colcon build --packages-select giraffe_bot_slam --symlink-install

# 환경 로드
source install/setup.bash
```

---

## 3단계: 실행

### 터미널 배치 (총 3~4개)

**터미널 1 — ROS-TCP-Endpoint** (이미 실행 중일 것)
```bash
source /opt/ros/humble/setup.bash
source ~/ros2_ws/install/setup.bash
ros2 run ros_tcp_endpoint default_server_endpoint --ros-args -p ROS_IP:=0.0.0.0
```

**Unity에서 Play 클릭**

**터미널 2 — SLAM 전체 파이프라인**
```bash
source /opt/ros/humble/setup.bash
source ~/ros2_ws/install/setup.bash
export LIBGL_ALWAYS_SOFTWARE=1

# 기본 (전면 LiDAR만)
ros2 launch giraffe_bot_slam slam_launch.py

# 또는: 전면+후면 병합 스캔
ros2 launch giraffe_bot_slam slam_launch.py use_merged_scan:=true

# 또는: robot_02
ros2 launch giraffe_bot_slam slam_launch.py robot_ns:=robot_02

# 또는: RViz 없이 (별도로 열 경우)
ros2 launch giraffe_bot_slam slam_launch.py use_rviz:=false
```

**터미널 3 — 디버깅/확인용**
```bash
source /opt/ros/humble/setup.bash

# TF 트리 확인
ros2 run tf2_tools view_frames

# 토픽 주파수 확인
ros2 topic hz /robot_01/lidar2d_f/scan
ros2 topic hz /map

# TF 연결 확인
ros2 run tf2_ros tf2_echo map robot_01/base_link
```

---

## 4단계: RViz2에서 맵 확인

launch 파일에 RViz가 포함되어 있으므로 자동으로 열립니다.

**수동으로 여는 경우:**
```bash
export LIBGL_ALWAYS_SOFTWARE=1
ros2 run rviz2 rviz2 -d ~/ros2_ws/install/giraffe_bot_slam/share/giraffe_bot_slam/rviz/slam_view.rviz
```

**RViz에서 확인할 것:**
- **Fixed Frame**: `map` (좌상단)
- **SLAM Map** (회색 occupancy grid): 벽/장애물이 검은색, 빈 공간이 밝은 회색
- **Front LiDAR** (초록): 실시간 스캔 포인트
- **Rear LiDAR** (노랑): 실시간 스캔 포인트
- **TF**: map → odom → base_link 체인

**매핑하기:**
Unity에서 로봇을 이동시키면 (키보드/cmd_vel) 실시간으로 맵이 확장됩니다.

---

## 5단계: 맵 저장

### 방법 A: 스크립트 사용 (권장)
```bash
# 기본 이름으로 저장
bash ~/ros2_ws/install/giraffe_bot_slam/share/giraffe_bot_slam/scripts/save_map.sh

# 이름 지정
bash ~/ros2_ws/install/giraffe_bot_slam/share/giraffe_bot_slam/scripts/save_map.sh warehouse_v1
```

### 방법 B: 수동 명령어
```bash
# OccupancyGrid → PGM + YAML (nav2에서 사용)
ros2 run nav2_map_server map_saver_cli -f ~/maps/my_map

# slam_toolbox 포즈그래프 직렬화 (나중에 이어서 매핑 가능)
ros2 service call /slam_toolbox/serialize_map \
  slam_toolbox/srv/SerializePoseGraph \
  "{filename: '$HOME/maps/my_map'}"
```

### 저장된 파일
```
~/maps/
├── my_map.pgm          # 맵 이미지 (nav2_map_server용)
├── my_map.yaml         # 맵 메타데이터
├── my_map.posegraph    # slam_toolbox 포즈그래프
└── my_map.data         # slam_toolbox 스캔 데이터
```

---

## 6단계: 저장된 맵 로드 (Localization 모드)

이미 만든 맵 위에서 위치 추정만 하려면:

```bash
# slam_toolbox_params.yaml에서 mode 변경:
#   mode: mapping  →  mode: localization
# 또는 launch 시 파라미터 오버라이드:

ros2 launch giraffe_bot_slam slam_launch.py
# 별도 터미널에서:
ros2 service call /slam_toolbox/deserialize_map \
  slam_toolbox/srv/DeserializePoseGraph \
  "{filename: '$HOME/maps/my_map', match_type: 1}"
```

---

## 트러블슈팅

### "No map received" (RViz에 맵이 안 보임)

1. **TF 체인 확인:**
   ```bash
   ros2 run tf2_ros tf2_echo map robot_01/base_link
   ```
   → 에러 없이 transform이 출력되어야 함

2. **스캔 데이터 확인:**
   ```bash
   ros2 topic echo /robot_01/lidar2d_f/scan --once
   ```
   → ranges에 유효한 값이 있어야 함

3. **slam_toolbox 로그 확인:**
   → "Failed to compute pose" 등의 에러가 있으면 스캔 데이터 또는 TF 문제

### "Transform timeout" 에러

Unity TCP 지연으로 TF가 늦게 도착할 수 있음.
→ `slam_toolbox_params.yaml`에서 `transform_timeout: 0.5`로 증가

### RViz가 검은 화면 / 크래시

```bash
export LIBGL_ALWAYS_SOFTWARE=1  # 반드시 설정!
```

### 맵이 겹치거나 어긋남 (Drift)

- Identity odometry의 한계 — 로봇이 빠르게 이동하면 drift 발생
- **해결:** `minimum_travel_distance`를 0.1~0.2로 줄여서 더 자주 스캔 매칭
- **더 나은 해결:** Unity에서 odom 데이터를 발행하도록 수정

### 멀티 로봇

각 로봇마다 별도 launch 실행:
```bash
# 터미널 A
ros2 launch giraffe_bot_slam slam_launch.py robot_ns:=robot_01

# 터미널 B  
ros2 launch giraffe_bot_slam slam_launch.py robot_ns:=robot_02
```
주의: 멀티 로봇 시 map/odom 프레임 충돌을 피하려면 
slam_toolbox의 map_frame/odom_frame도 네임스페이스를 붙여야 함.

---

## 파일 구조

```
giraffe_bot_slam/
├── CMakeLists.txt
├── package.xml
├── config/
│   ├── slam_toolbox_params.yaml    # SLAM 핵심 설정
│   └── pc2scan_params.yaml         # 3D→2D 변환 설정 (선택)
├── launch/
│   └── slam_launch.py              # 전체 파이프라인 launch
├── rviz/
│   └── slam_view.rviz              # RViz 레이아웃
└── scripts/
    ├── fake_odom_publisher.py      # odom→base_link TF 발행
    ├── merge_scans.py              # 전면+후면 스캔 병합 (선택)
    └── save_map.sh                 # 맵 저장 스크립트
```
