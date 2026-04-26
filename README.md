# Smart Logistics Hub

디지털 트윈 기반 자동화 물류 시스템. AMR(자율이동로봇)이 창고 내 토트(Tote)를 자율적으로 픽업·이송하고, FMS(Fleet Management System)가 다수 로봇의 미션을 통합 관리합니다.

SSAFY 14기 특화 프로젝트 (2026.02.27 ~ 2026.03.30)

---

## 개요

물류 창고 자동화의 핵심인 다수 자율로봇 운영을 디지털 트윈 환경에서 검증하고, 실제 임베디드 펌웨어와 동일한 인터페이스로 제어할 수 있도록 설계한 프로젝트입니다.

- **현실 측**: STM32H7 기반 펌웨어 + ROS2 Humble 자율주행 스택
- **가상 측**: Unity 기반 디지털 트윈 시뮬레이션 (시각화 + 합성 데이터 생성)
- **공통 제어부**: Rust로 구현된 FMS 서버가 gRPC로 실/가상 로봇을 동일하게 지휘

이 구조는 시뮬레이션에서 검증한 동작을 실제 로봇에 그대로 옮길 수 있는 sim-to-real 파이프라인을 지향합니다.

---

## 기술 스택

| 영역 | 사용 기술 |
|---|---|
| 펌웨어 | Zephyr RTOS, C/C++, STM32H723ZG, TensorFlow Lite Micro |
| FMS 서버 | Rust 2024, tonic (gRPC), axum (REST/WS), sqlx, tokio |
| AMR 자율주행 | ROS2 Humble, Python, Nav2, SLAM Toolbox |
| 디지털 트윈 | Unity 6, PhysX, ROS-TCP-Connector |
| Perception / 학습 | PyTorch 2.10, JAX/Flax, Hugging Face transformers, YOLOv8 |
| 웹 대시보드 | Next.js 14, React 18, Three.js, Zustand |
| 데이터베이스 | PostgreSQL 14 |
| 인프라 | Docker Compose, Nginx, Let's Encrypt |

---

## 시스템 구조

```
                 ┌────────────────────────────────────┐
                 │       FMS Server (Rust)            │
                 │   gRPC :8001    REST/WS :8080      │
                 └──┬─────────────────────────────┬───┘
                    │                             │
            gRPC 양방향 스트림              REST + WebSocket
                    │                             │
        ┌───────────┴────────────┐        ┌──────┴──────┐
        │     AMR (ROS2)         │        │  Web 대시보드 │
        │  Nav2 자율주행          │        │  (Next.js)   │
        │  SLAM, Odometry        │        │  3D 시각화    │
        └───────────┬────────────┘        └─────────────┘
                    │
        ┌───────────┴────────────┐
        │  실 로봇 (STM32H7)      │
        │  Zephyr RTOS 펌웨어     │
        │   ─ 또는 ─              │
        │  Unity 디지털 트윈       │
        │  (PhysX 시뮬레이션)     │
        └────────────────────────┘
```

- **미션 수명주기**: 웹 대시보드/API에서 미션 생성 → FMS가 유휴 로봇에 할당 → AMR이 Nav2로 자율주행하며 단계별 상태(`Idle / Moving / Picking / ...`)를 gRPC 스트림으로 보고 → FMS가 WebSocket으로 대시보드에 실시간 브로드캐스트.
- **로봇 제어 일원화**: 실 로봇과 디지털 트윈은 동일한 ROS2 토픽/액션 인터페이스를 사용하므로, FMS 입장에서는 두 종류의 로봇을 구분 없이 다룰 수 있습니다.
- **Perception**: 카메라(RGB+Depth) 기반으로 토트·선반·장애물을 감지. 그립 결정은 rule-based 휴리스틱(목표 토트 ID, 선반 슬롯 높이 매칭, IK 검증)으로 수행.

---

## 주요 기능

- 다수 AMR 동시 제어 및 미션 큐잉 (FMS)
- ROS2 Nav2 기반 자율주행 + SLAM
- 토트 픽업·이송·드롭오프 시퀀스 (수직 슬롯 정렬, 듀얼 흡착 그리퍼)
- 디지털 트윈 시뮬레이션 (Unity 물리 엔진)
- 합성 데이터 생성 파이프라인 (URP 렌더링 → 자동 라벨링)
- 카메라 기반 토트/선반 인식 (YOLOv8)
- 실시간 모니터링 대시보드 (3D 뷰, 미션 상태, 배터리)
- 비상정지(E-Stop) 및 충전 도킹

---

## 디지털 트윈으로서의 설계

이 프로젝트의 핵심은 "현실에서도 그대로 동작 가능한" 가상 로봇을 만드는 것입니다.

- **인터페이스 동등성**: Unity 시뮬레이션 로봇은 실 로봇과 동일한 ROS2 토픽(`/odom`, `/cmd_vel`, `/joint_states`, `/scan` 등)을 발행/구독합니다. FMS·Nav2·Perception 어떤 모듈도 "지금 다루는 로봇이 실물인지 가상인지" 알 필요가 없습니다.
- **물리 기반 시뮬레이션**: PhysX로 관성·마찰·그립 실패까지 모사하므로, 시뮬에서 통과한 동작 시퀀스가 실 환경에서도 합리적인 출발점이 됩니다.
- **합성 데이터 수집**: URP 렌더링으로 다양한 조명·배치 조건의 학습 이미지를 자동 라벨과 함께 생성, perception 모델 학습 데이터셋으로 활용합니다.

---

## 학습 파이프라인 (탐색 단계)

End-to-End VLA(Vision-Language-Action) 모델 적용을 탐색하며 다음 파이프라인을 구축했습니다.

1. YOLOv8 + 역기구학(IK) 기반 자동 라벨링 봇으로 시뮬레이션 환경에서 학습 데이터 수집
2. (선택) Gymnasium + PPO로 강화학습 기반 제어 정책 실험
3. Octo 모델 파인튜닝 시도 (`Digital Twin/VLA_train/`)

최종 시연에서는 안정성 확보를 위해 **rule-based 제어**로 회귀했고, VLA 코드와 학습 데이터는 후속 연구를 위해 레포에 보존되어 있습니다.

---

## 디렉터리 구조

| 경로 | 설명 |
|---|---|
| `firmware/` | Zephyr RTOS 펌웨어 (STM32H723ZG, TFLite Micro) |
| `Digital Twin/AMR/` | ROS2 자율주행 노드 (Nav2 연동) |
| `Digital Twin/FMS/` | Rust gRPC + REST 서버, PostgreSQL, Nginx 설정 |
| `Digital Twin/Robot/` | 로봇 미션 시퀀스 정의 (픽업 → 이송 → 드롭오프) |
| `Digital Twin/giraffe/` | Unity ↔ ROS2 ↔ FMS 연결 ROS2 패키지 |
| `Digital Twin/VLA_train/` | Octo 파인튜닝 + 추론 스크립트 (탐색용) |
| `Digital Twin/logisticscipt/` | Unity C# 로봇 제어/센서/카메라 스크립트 |

---

## 실행 방법

사전 준비: Docker, ROS2 Humble, Unity 6, Rust 1.75+.

```bash
# FMS 서버
cd "Digital Twin/FMS"
docker compose up -d --build

# AMR (ROS2 워크스페이스 빌드 후)
cd "Digital Twin/AMR"
colcon build && source install/setup.bash
ros2 launch giraffe_nav2 bringup.launch.py

# 디지털 트윈 (Unity)
# Digital Twin/logisticscipt 를 Unity 6 프로젝트로 열고 실행

# 펌웨어 (Zephyr)
cd firmware
west build -b nucleo_h723zg && west flash
```

미션 생성·모니터링은 웹 대시보드에서 수행하거나 FMS REST API(`POST /missions`)를 직접 호출할 수 있습니다.
