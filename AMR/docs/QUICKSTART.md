# GiraffeBot Agent — 새 환경 세팅 가이드

새 Unity DT 환경에서 이 프로젝트를 처음부터 세팅하는 전체 과정입니다.

---

## 전제 조건

| 항목 | 요구 사항 |
|------|----------|
| OS | Windows 10/11 + WSL2 (Ubuntu 22.04) |
| Unity | 2021.3 LTS 이상 + ROS-TCP-Connector 패키지 |
| ROS2 | Humble (WSL2에 설치) |
| 네트워크 | Unity(Windows)와 WSL2 간 TCP 통신 가능 |

---

## Phase 1: WSL2 환경 구축 (최초 1회)

### 1-1. 프로젝트 클론

```bash
cd ~
git clone <repository-url> giraffe-robot-agent
cd giraffe-robot-agent
git submodule update --init --recursive   # ROS-TCP-Endpoint
```

### 1-2. 의존성 설치 + 빌드

```bash
bash scripts/setup.sh
```

이 스크립트가 수행하는 것:
- ROS2 Nav2, slam_toolbox 등 패키지 설치
- gRPC Python 라이브러리 설치
- FMS proto 파일 컴파일
- ROS2 워크스페이스 빌드

### 1-3. 환경 변수 등록 (선택)

매번 source하지 않으려면 `~/.bashrc`에 추가:

```bash
echo 'source /opt/ros/humble/setup.bash' >> ~/.bashrc
echo 'source ~/giraffe-robot-agent/ros2_ws/install/setup.bash' >> ~/.bashrc
```

---

## Phase 2: Unity DT 환경 설정

### 2-1. ROS-TCP-Connector 설치

Unity Package Manager에서:
1. `+` > Add package from git URL
2. `https://github.com/Unity-Technologies/ROS-TCP-Connector.git?path=/com.unity.robotics.ros-tcp-connector`

### 2-2. ROS 연결 설정

Unity 메뉴: `Robotics` > `ROS Settings`:
- **ROS IP Address**: WSL2 IP (터미널에서 `hostname -I`로 확인)
- **ROS Port**: `10000`

### 2-3. 로봇 오브젝트에 스크립트 부착

`unity_scripts/` 폴더의 스크립트를 Unity 프로젝트에 복사한 후:

**로봇 루트 오브젝트에 부착:**
1. `GiraffeBotSensorManager.cs` — 이것만 부착하면 나머지는 자동 부착됨

**SensorManager가 자동으로 추가하는 컴포넌트:**
- `ROS2OdomPublisher` — odometry 발행
- `ROS2TFPublisher` — 센서 TF 발행
- `ROS2LaserScanPublisher` — 2D LiDAR 데이터 발행
- `ROS2CmdVelSubscriber` — 이동 명령 수신 (옴니디렉셔널)
- `ROS2PointCloud2Publisher` — 3D LiDAR 데이터 발행 (선택)

**SensorManager Inspector 설정:**
- `Robot Namespace`: `robot_01` (멀티 로봇 시 robot_02 등)
- `Ros IP Address`: WSL2 IP
- `Ros Port`: `10000`
- `Start Mode`: `SlamMapping` (매핑 시) 또는 `Navigation` (주행 시)

### 2-4. 센서 마운트 포인트

로봇 하위 오브젝트에 아래 이름의 빈 오브젝트가 필요합니다:
- `lidar2d_f` — 전방 2D LiDAR 위치
- `lidar2d_r` — 후방 2D LiDAR 위치 (선택)
- `lidar3d_fl`, `lidar3d_rr` — 3D LiDAR 위치 (선택)

SensorManager가 이름으로 자동 탐색합니다.

### 2-5. Unity 필수 설정

**반드시 활성화:**
- `Edit` > `Project Settings` > `Player` > **Run In Background** ✅

이것이 꺼져 있으면 Unity 창이 포커스를 잃을 때 센서 데이터 발행이 중단됩니다.

---

## Phase 3: SLAM 매핑 (새 맵이 필요한 경우)

이미 `maps/` 폴더에 맵이 있으면 이 단계는 건너뛰세요.

### 3-1. ROS-TCP-Endpoint 실행

```bash
# WSL2 터미널 1
source /opt/ros/humble/setup.bash
source ~/giraffe-robot-agent/ros2_ws/install/setup.bash
ros2 run ros_tcp_endpoint default_server_endpoint --ros-args -p ROS_IP:=0.0.0.0
```

### 3-2. Unity에서 Play

### 3-3. SLAM 실행

```bash
# WSL2 터미널 2
bash ~/giraffe-robot-agent/scripts/run_slam.sh
```

### 3-4. 로봇을 이동시켜 매핑

Unity에서 RobotController(키보드)로 로봇을 물류센터 전체를 돌아다니며 매핑합니다.
RViz2에서 실시간으로 맵이 생성되는 것을 확인할 수 있습니다.

### 3-5. 맵 저장

```bash
# WSL2 터미널 3
bash ~/giraffe-robot-agent/scripts/save_map.sh logistic_center_DT
```

저장 위치: `maps/logistic_center_DT.pgm` + `.yaml`

### 3-6. (선택) 맵 수동 편집

맵 품질이 낮은 영역이 있으면:
1. `.pgm` 파일을 이미지 편집기(GIMP 등)로 열기
2. 흰색(254) = 이동 가능, 검은색(0) = 장애물
3. 통로가 막혀 있으면 흰색으로 칠해 통로 확보
4. PGM 형식으로 저장

---

## Phase 4: Nav2 자율주행

### 4-1. ROS-TCP-Endpoint 실행 (이미 실행 중이면 생략)

```bash
# WSL2 터미널 1
ros2 run ros_tcp_endpoint default_server_endpoint --ros-args -p ROS_IP:=0.0.0.0
```

### 4-2. Unity에서 Play

- `RobotController` 컴포넌트가 있다면 **비활성화** (Nav2와 충돌 방지)
- SensorManager의 `Start Mode`를 `Navigation`으로 설정

### 4-3. Nav2 실행

```bash
# WSL2 터미널 2
bash ~/giraffe-robot-agent/scripts/run_nav2.sh robot_01 1
```

인자 설명:
- `robot_01`: 로봇 네임스페이스
- `1`: FMS cart_id

### 4-4. RViz2에서 테스트

1. RViz2가 자동으로 열립니다
2. **2D Pose Estimate** (보통 불필요): 초기 위치가 맞지 않을 때만 사용
3. **2D Goal Pose**: 클릭 + 드래그로 목표 설정 → 로봇이 자동 이동

### 4-5. 멀티 로봇

```bash
# 터미널 A
bash scripts/run_nav2.sh robot_01 1

# 터미널 B (별도)
bash scripts/run_nav2.sh robot_02 2
```

Unity에서도 각 로봇의 SensorManager `Robot Namespace`를 다르게 설정해야 합니다.

---

## Phase 5: FMS 연동

FMS gRPC 서버가 실행 중일 때:

```bash
bash scripts/run_nav2.sh robot_01 1 fms-server:50051
```

`fms_nav2_bridge.py`가 자동으로 FMS 서버에 연결하여:
- 미션(경로 노드 시퀀스) 수신
- 격자 단위 Nav2 이동 실행
- 장애물 감지 시 대기/우회/서버 재요청
- 상태(위치, 배터리, 미션 진행률) 실시간 보고

---

## 로봇 동작 특성

### 옴니디렉셔널 이동
- 차체가 **회전하지 않음** (항상 같은 방향)
- 전후좌우 + 대각선 직선 이동만 수행
- 맵의 상하좌우 = 로봇의 상하좌우 (항상 일치)

### 센서 구성
- **2D LiDAR** (SICK TiM781): 전방 1개 (SLAM + Navigation)
- **3D LiDAR** (Ouster OS1): 2개 (Navigation 모드에서 활성화, 선택)

### 주요 파라미터
| 항목 | 값 |
|------|-----|
| 최대 속도 | 0.8 m/s |
| 로봇 크기 | 2.0m x 2.6m |
| 안전 여유 | +20cm (각 변) |
| LiDAR 범위 | 25m |
| 제어 주기 | 20Hz |

---

## 트러블슈팅

### Unity에서 로봇이 움직이지 않음
- `RobotController` 컴포넌트가 활성화되어 있으면 비활성화
- WSL2에서 `ros2 topic echo /robot_01/cmd_vel`로 명령이 오는지 확인
- Unity Console에서 `CmdVel Subscriber` 로그 확인

### Nav2 Goal이 즉시 ABORTED
- `navigate_to_pose.xml` BT 파일 경로 확인
- `ros2 topic echo /robot_01/odom`으로 odom 데이터 확인
- TF 체인 확인: `ros2 run tf2_ros tf2_echo map robot_01/base_link`

### AMCL 위치가 틀림
- RViz2에서 `2D Pose Estimate`로 수동 보정
- Unity의 `Run In Background` 확인
- 맵과 실제 환경의 차이가 크면 맵 재생성 또는 수동 편집

### 경로가 생성되지 않음 (특정 영역)
- 맵에서 해당 영역이 회색(미탐색)이면 → `allow_unknown: true` (현재 적용됨)
- 통로가 너무 좁으면 → 맵 수동 편집으로 통로 확보
- footprint(3.0m x 2.4m)보다 넓은 통로가 필요

### RViz2 검은 화면
```bash
export LIBGL_ALWAYS_SOFTWARE=1
```

---

## 파일 구조 요약

```
giraffe-robot-agent/
├── README.md                          # 프로젝트 개요
├── .gitignore
├── ros2_ws/src/
│   ├── giraffe_nav2/                  # Nav2 + FMS
│   │   ├── config/nav2_params.yaml    # ← 로봇 파라미터 수정 시
│   │   ├── launch/                    # ← 실행 구조 수정 시
│   │   ├── proto/fms.proto            # ← FMS 인터페이스 수정 시
│   │   └── scripts/fms_nav2_bridge.py # ← FMS 로직 수정 시
│   ├── giraffe_bot_slam/              # SLAM
│   └── ros_tcp_endpoint/              # Unity 통신 (submodule)
├── maps/                              # SLAM 맵 (.pgm + .yaml)
├── unity_scripts/                     # Unity 참조용 스크립트
├── scripts/                           # 실행 스크립트
│   ├── setup.sh                       # 초기 설치 + 빌드
│   ├── run_nav2.sh                    # Nav2 실행
│   ├── run_slam.sh                    # SLAM 실행
│   └── save_map.sh                    # 맵 저장
└── docs/
    ├── README.md                      # 기술 문서 (로봇 사양, 아키텍처, 설정)
    └── QUICKSTART.md                  # ← 이 문서 (새 환경 세팅 가이드)
```
