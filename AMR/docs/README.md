# GiraffeBot AMR — 기술 문서

## 1. 개요

물류센터 DT(Digital Twin) 시뮬레이션 환경에서 동작하는 자율주행 물류 로봇(AMR) 에이전트.

| 항목 | 내용 |
|------|------|
| 로봇 | GiraffeBot (2.6m x 2.0m, 옴니디렉셔널 메카넘 휠) |
| 시뮬레이터 | Unity Digital Twin (Windows) |
| 로봇 제어 | ROS2 Humble (WSL2) |
| 자율주행 | Nav2 1.1.20 (AMCL + DWB Local Planner + NavFn) |
| FMS 연동 | gRPC 양방향 스트리밍 |
| Unity ↔ ROS2 통신 | ROS-TCP-Connector / ROS-TCP-Endpoint |

---

## 2. 시스템 아키텍처

```
[Unity (Windows)]                          [WSL2 (ROS2 Humble)]
  GiraffeBotSensorManager                    Nav2 Stack
    ├── Lidar2D_SickTiM781 (전방)              ├── AMCL (위치 추정)
    ├── ROS2LaserScanPublisher ──────────────> │   └── /robot_01/lidar2d_f/scan
    ├── ROS2OdomPublisher ───────────────────> │   /robot_01/odom
    ├── ROS2TFPublisher ─────────────────────> │   /tf
    ├── ROS2CmdVelSubscriber <─────────────── │   /robot_01/cmd_vel
    └── (3D LiDAR, 후방 2D - 확장용)           ├── Controller Server (DWB)
                                              ├── Planner Server (NavFn)
                                              ├── BT Navigator
                                              ├── map_server (PGM 맵)
                                              └── fms_nav2_bridge (FMS ↔ Nav2)
```

### TF 트리

```
map                    (AMCL 발행)
 └── robot_01/odom     (OdomPublisher 발행)
      └── robot_01/base_link
           ├── robot_01/lidar2d_f_link   (TFPublisher 발행)
           ├── robot_01/lidar2d_r_link
           ├── robot_01/lidar3d_fl_link
           └── robot_01/lidar3d_rr_link
```

---

## 3. 로봇 사양

### 물리 사양

| 항목 | 값 |
|------|-----|
| 차체 크기 | 2.0m (전후, ROS X) x 2.6m (좌우, ROS Y) |
| 경로 계획 footprint | 2.4m x 3.0m (+20cm 안전 여유) |
| 구동 방식 | 메카넘 휠 4개 (wrr, wrl, wfr, wfl) |
| 최대 속도 | 0.8 m/s (전후/좌우 동일) |
| 제어 주기 | 20Hz |

### 센서 구성

| 센서 | 모델 | 용도 | 기본 상태 |
|------|------|------|----------|
| 2D LiDAR (전방) | SICK TiM781 | SLAM + Navigation | 활성 |
| 2D LiDAR (후방) | SICK TiM781 | Navigation 확장 | 비활성 |
| 3D LiDAR x2 | Ouster OS1-32 | costmap 확장 | 비활성 |

### 2D LiDAR 파라미터 (SICK TiM781)

| 파라미터 | 값 |
|----------|-----|
| maxRange | 25.0m |
| minRange | 0.05m |
| scanAngle | 270° |
| angularResolution | 0.33° |
| scanFrequency | 15Hz |

---

## 4. 옴니디렉셔널 이동 모드

### 개념

- 로봇이 메카넘 휠로 **전후좌우 모든 방향 이동 가능**
- **차체 자체는 회전하지 않고 항상 같은 방향 유지**
- 맵의 상하좌우 = 로봇의 상하좌우 (항상 일치)

### Unity 측 구현 (ROS2CmdVelSubscriber.cs)

```csharp
// 초기 방향을 고정값으로 저장
fixedRotation = rootBody.transform.rotation;

// FixedUpdate:
// angular.z 무시 — 차체 회전 없음
Vector3 localVel = new Vector3(-navLinY, 0f, navLinX);
Vector3 worldVel = fixedRotation * localVel;
rootBody.TeleportRoot(
    rootBody.transform.position + worldVel * dt,
    fixedRotation);  // 방향 항상 고정
```

### Nav2 측 설정

```yaml
# 속도 제한
max_vel_x: 0.8    / min_vel_x: -0.8    # 전후
max_vel_y: 0.8    / min_vel_y: -0.8    # 좌우
max_vel_theta: 0.0                      # 회전 없음

# 샘플링
vx_samples: 9  / vy_samples: 9  / vtheta_samples: 1

# DWB Critics (회전 관련 제거)
critics: ["Oscillation", "BaseObstacle", "PathDist", "GoalDist"]

# Goal Checker
yaw_goal_tolerance: 3.14    # π rad (어떤 방향이든 도착 인정)

# AMCL
robot_model_type: "nav2_amcl::OmniMotionModel"

# Recovery (Spin 제거)
behavior_plugins: ["backup", "wait"]
```

### Footprint

```yaml
# 실제: 2.0m(X) x 2.6m(Y), 버퍼: +20cm = 2.4m x 3.0m
footprint: "[[-1.2,-1.5],[-1.2,1.5],[1.2,1.5],[1.2,-1.5]]"
inflation_radius: 1.0
cost_scaling_factor: 3.0
```

---

## 5. 멀티 로봇 네임스페이스

모든 ROS2 토픽과 TF frame에 `robotNamespace`를 적용하여 멀티 로봇 확장 가능:

| 항목 | 패턴 | 예시 (robot_01) |
|------|------|-----------------|
| Topic | `/{ns}/sensor/type` | `/robot_01/lidar2d_f/scan` |
| TF Frame | `{ns}/frame` | `robot_01/base_link` |
| Odom | `/{ns}/odom` | `/robot_01/odom` |
| CmdVel | `/{ns}/cmd_vel` | `/robot_01/cmd_vel` |

멀티 로봇 실행:
```bash
bash scripts/run_nav2.sh robot_01 1    # 터미널 A
bash scripts/run_nav2.sh robot_02 2    # 터미널 B
```

---

## 6. FMS 연동

### gRPC 인터페이스

- **서비스**: `FleetManagement.ControlStream` (양방향 스트리밍)
- **프로토**: `ros2_ws/src/giraffe_nav2/proto/fms.proto`

### 동작 흐름

1. FMS 서버가 `MissionCommand` 전송 (격자 노드 시퀀스 + 대안 경로)
2. `fms_nav2_bridge.py`가 노드 단위로 Nav2 `NavigateToPose` 액션 호출
3. 장애물 감지 시:
   - 일시적 (사람, 이동 중 로봇) → 로컬 대기 후 재시도
   - 지속적 (고장 로봇, 낙하 화물) → 대안 경로 전환 또는 서버에 reroute 요청
4. `CartStatus` 스트리밍으로 상태 실시간 보고 (위치, 미션 진행률, 장애물 정보)

---

## 7. 프로젝트 파일 구조

```
AMR/
├── README.md                          # 프로젝트 루트 안내
├── .gitignore
├── ros2_ws/src/
│   ├── giraffe_nav2/                  # Nav2 자율주행 + FMS 브릿지
│   │   ├── config/
│   │   │   ├── nav2_params.yaml       #   Nav2 전체 파라미터
│   │   │   ├── navigate_to_pose.xml   #   커스텀 BT XML
│   │   │   └── nav2_default.rviz      #   RViz 레이아웃
│   │   ├── launch/
│   │   │   └── giraffe_nav2.launch.py #   Nav2 + FMS 통합 런치
│   │   ├── proto/
│   │   │   └── fms.proto              #   FMS gRPC 인터페이스 정의
│   │   └── scripts/
│   │       ├── fms_nav2_bridge.py     #   FMS ↔ Nav2 브릿지
│   │       ├── nav2_goal_test.py      #   Nav2 목표 테스트
│   │       └── initial_pose_setter.py #   초기 위치 설정
│   │
│   ├── giraffe_bot_slam/              # SLAM 매핑
│   │   ├── config/
│   │   │   ├── slam_toolbox_params.yaml
│   │   │   └── pc2scan_params.yaml
│   │   ├── launch/slam_launch.py
│   │   └── scripts/
│   │       ├── fake_odom_publisher.py
│   │       ├── merge_scans.py
│   │       └── save_map.sh
│   │
│   └── ros_tcp_endpoint/              # Unity 통신 (git submodule)
│
├── maps/                              # SLAM 맵 데이터
│   ├── logistic_center_DT.pgm        #   맵 이미지
│   └── logistic_center_DT.yaml       #   맵 메타데이터
│
├── unity_scripts/                     # Unity DT 측 스크립트 (참조용)
│   ├── ROS2/
│   │   ├── ROS2CmdVelSubscriber.cs   #   이동 명령 수신 (옴니)
│   │   ├── ROS2OdomPublisher.cs      #   odometry 발행
│   │   ├── ROS2TFPublisher.cs        #   센서 TF 발행
│   │   ├── ROS2LaserScanPublisher.cs #   2D LiDAR 발행
│   │   └── ROS2PointCloud2Publisher.cs # 3D LiDAR 발행
│   └── Sensors/
│       ├── GiraffeBotSensorManager.cs #  센서 중앙 관리자
│       ├── LidarSensorBase.cs         #  LiDAR 베이스 클래스
│       ├── Lidar2D_SickTiM781.cs      #  2D LiDAR 구현
│       ├── Lidar3D_OusterOS1.cs       #  3D LiDAR 구현
│       └── LidarVisualizer.cs         #  시각화
│
├── scripts/                           # 실행 편의 스크립트
│   ├── setup.sh                       #   의존성 설치 + 빌드
│   ├── run_nav2.sh                    #   Nav2 + FMS 실행
│   ├── run_slam.sh                    #   SLAM 매핑 실행
│   └── save_map.sh                    #   맵 저장
│
└── docs/
    ├── README.md                      #   기술 문서 (이 문서)
    └── QUICKSTART.md                  #   새 환경 세팅 가이드
```

---

## 8. 해결된 기술적 이슈

| 이슈 | 원인 | 해결 |
|------|------|------|
| Nav2 Goal 즉시 ABORTED | `error_code_names`가 BT XML과 호환 불가 | 커스텀 BT XML 생성 (`navigate_to_pose.xml`) |
| Unity에서 로봇 미이동 | cmd_vel subscriber 없음 + 토픽명 불일치 | `ROS2CmdVelSubscriber.cs` 작성 + `ArticulationBody.TeleportRoot()` |
| 도착 시 360° 회전 | DWB `RotateToGoal` + tight yaw tolerance | 옴니 모드 전환 (회전 자체 비활성화) |
| 곡선 경로 | GoalDist 가중치 과도 | PathDist 64.0 / GoalDist 24.0 + sim_time 2.0s |
| 벽 충돌 | `robot_radius: 0.45` (실제 크기 대비 과소) | 직사각형 footprint + 20cm 버퍼 |
| 목적지 오버슈팅 | 10Hz 제어 + 약한 감속 | 20Hz + decel_lim -4.0 + max_vel 0.8 m/s |
| 맵 미탐색 영역 | SLAM 탐색 부족 | 맵 수동 편집 + `allow_unknown: true` |
| AMCL 위치 추정 실패 | Unity "Run In Background" 미설정 | Player Settings에서 활성화 |

---

## 9. 의존성

| 패키지 | 용도 |
|--------|------|
| ROS2 Humble | 로봇 미들웨어 |
| nav2 (navigation2) | 자율주행 스택 |
| slam_toolbox | SLAM 매핑 |
| ROS-TCP-Endpoint | Unity ↔ ROS2 통신 |
| grpcio, grpcio-tools | FMS gRPC 통신 |

---

## 10. 향후 확장

- **멀티 로봇**: `robotNamespace`를 `robot_02`, `robot_03` 등으로 변경하여 추가 배치
- **FMS 연동**: 중앙 FMS 서버에서 미션 할당 → Nav2 자동 이동
- **로봇팔 강화학습**: `ros2_ws/src/`에 manipulation 패키지 추가 예정
