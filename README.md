# Smart Logistics Hub

디지털 트윈 환경에서 시뮬레이션되는 자동화 물류 로봇 시스템과, 현장 작업자–관제센터를 음성으로 잇는 IoT 헬멧을 결합한 풀스택 프로젝트.

SSAFY 14기 특화 프로젝트 (2026.02.27 ~ 2026.03.30)

---

## 개요

물류 창고 자동화에서 자율로봇 운영의 검증과 현장 작업자 지원을 한 시스템 안에서 다룹니다.

- **디지털 트윈 (시뮬레이션)** — 다수의 AMR(자율이동로봇)이 Unity 가상 환경에서 토트(Tote)를 픽업·이송·드롭오프합니다. 로봇 제어부는 ROS2 + Nav2 자율주행 스택 위에 올라가며, FMS(Fleet Management System)가 미션을 통합 관리합니다. 본 프로젝트의 **로봇은 모두 시뮬레이션이며 실 하드웨어는 없습니다.**
- **작업자 헬멧 (실 IoT 디바이스)** — 자동화 환경에서 예외가 생기는 *에러 처리 구역*에 배치된 작업자가 wake word로 헬멧을 깨우면, 음성으로 관제센터와 양방향 소통합니다. 작업 완료 보고나 에러 대응에 사용됩니다.

---

## 기술 스택

| 영역 | 사용 기술 |
|---|---|
| FMS 서버 | Rust 2024, tonic (gRPC), axum (REST/WS), sqlx, tokio |
| AMR 자율주행 | ROS2 Humble, Python, Nav2, SLAM Toolbox |
| 시뮬레이션 | Unity 6, PhysX, ROS-TCP-Connector |
| 작업자 헬멧 펌웨어 | Zephyr RTOS, STM32H723ZG (Nucleo), C, TensorFlow Lite Micro |
| 헬멧 입출력 | I2S 오디오 (마이크/스피커), 정적 IPv4 + TCP 소켓 |
| 음성 처리 (서버) | STT/TTS API 연동, 큐 기반 응답 처리 |
| Perception | OpenCV 기반 rule-based 인식 |
| 학습 (탐색) | PyTorch 2.10, JAX/Flax, Hugging Face transformers (Octo 파인튜닝 실험) |
| 웹 대시보드 | Next.js 14, React 18, Three.js, Zustand |
| 데이터베이스 | PostgreSQL 14 |
| 인프라 | Docker Compose, Nginx, Let's Encrypt |

---

## 시스템 구조

```
                    ┌──────────────────────────────────┐
                    │      FMS Server (Rust)           │
                    │  gRPC :8001    REST/WS :8080     │
                    │  + 음성 큐 (TTS 폴링)             │
                    └──┬──────────────┬─────────────┬──┘
              gRPC 양방향 스트림      REST/WS    음성 텍스트
                       │              │             │
            ┌──────────┴──────────┐   │   ┌─────────┴──────────┐
            │   AMR (ROS2)        │   │   │ 작업자 헬멧         │
            │   Nav2 자율주행      │   │   │ (STM32H7 + Zephyr) │
            │   SLAM, Odometry    │   │   │                    │
            └──────────┬──────────┘   │   │ KWS (TFLite Micro) │
                       │              │   │  → wake word 감지  │
            ┌──────────┴──────────┐   │   │ I2S 마이크         │
            │  Unity 시뮬레이션    │   │   │  → 음성 캡처       │
            │  (PhysX, 로봇 다수)  │   │   │ I2S 스피커         │
            └─────────────────────┘   │   │  → TTS 재생        │
                                      │   └────────────────────┘
                              ┌───────┴────────┐
                              │  웹 대시보드    │
                              │  (Next.js)     │
                              │  3D 시각화      │
                              └────────────────┘
```

- **로봇 미션 흐름**: 웹 대시보드/API에서 미션 생성 → FMS가 유휴 로봇에 할당 → AMR이 ROS2 Nav2로 자율주행 → 단계별 상태(`Idle / Moving / Picking / ...`)를 gRPC 스트림으로 보고 → FMS가 WebSocket으로 대시보드에 실시간 브로드캐스트.
- **헬멧 음성 흐름**:
  1. 작업자가 wake word 발화 → STM32H7 위 Zephyr가 KWS 모델로 온디바이스 감지
  2. I2S 마이크로 음성 캡처 → TCP로 서버에 전송 → STT 변환 → 관제센터에 전달
  3. 관제센터 응답 텍스트 → FMS의 TTS 큐에 적재 → 헬멧이 폴링으로 수신 → I2S 스피커로 재생

---

## 주요 기능

### 디지털 트윈 (시뮬레이션 측)
- 다수 AMR 동시 운영 및 미션 큐잉 (FMS)
- ROS2 Nav2 기반 자율주행 + SLAM
- 토트 픽업·이송·드롭오프 시퀀스 (수직 슬롯 정렬, 듀얼 흡착 그리퍼)
- Unity 물리 엔진 기반 디지털 트윈 환경
- 합성 데이터 생성 파이프라인 (URP 렌더링 → 자동 라벨링)
- OpenCV 기반 토트/선반 인식 (rule-based 비전 + 역기구학)
- 실시간 모니터링 대시보드 (3D 뷰, 미션 상태, 배터리)

### 작업자 헬멧 (실 하드웨어)
- 온디바이스 wake word 감지 (TFLite Micro)
- I2S 마이크로 음성 입력, 스피커로 음성 출력
- 정적 IPv4 + TCP 소켓 기반 서버 통신
- STT를 통한 작업자 → 관제센터 음성 전달
- TTS 큐 폴링을 통한 관제센터 → 작업자 음성 응답
- 작업 완료 보고 및 에러 처리 구역에서의 양방향 소통

---

## 학습 파이프라인 (탐색 단계)

End-to-End VLA(Vision-Language-Action) 모델 적용을 검토하며 Octo 파인튜닝 실험을 진행했습니다 (`Digital Twin/VLA_train/Octo_finetune.ipynb`, `pi0_inference.py`). 안정성과 실시간성 확보를 위해 최종 시연에서는 **OpenCV + 역기구학 기반 rule-based 제어**를 사용했고, VLA 관련 노트북·스크립트는 후속 실험을 위해 레포에 보존되어 있습니다.

---

## 디렉터리 구조

| 경로 | 설명 |
|---|---|
| `firmware/` | 작업자 헬멧 펌웨어 (Zephyr RTOS, STM32H723ZG, KWS, I2S, 네트워킹) |
| `Digital Twin/AMR/` | ROS2 시뮬레이션 로봇용 자율주행 노드 (Nav2 연동) |
| `Digital Twin/FMS/` | Rust gRPC + REST/WS 서버, PostgreSQL, Nginx, 음성 큐 |
| `Digital Twin/Robot/` | 시뮬레이션 로봇 미션 시퀀스 정의 (픽업 → 이송 → 드롭오프) |
| `Digital Twin/giraffe/` | Unity ↔ ROS2 ↔ FMS 연결 ROS2 패키지 |
| `Digital Twin/VLA_train/` | Octo 파인튜닝 + 추론 스크립트 (탐색용) |
| `Digital Twin/logisticscipt/` | Unity C# 로봇 제어/센서/카메라 스크립트 |

---

## 실행 방법

사전 준비: Docker, ROS2 Humble, Unity 6, Rust 1.75+, Zephyr SDK + west.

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

# 작업자 헬멧 펌웨어
cd firmware
west build -b nucleo_h723zg && west flash
```

미션 생성·모니터링은 웹 대시보드에서 수행하거나 FMS REST API(`POST /missions`)를 직접 호출할 수 있습니다.
