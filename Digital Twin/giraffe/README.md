# giraffe_robot

Unity 디지털 트윈 환경에서 개별 로봇을 구동하는 ROS2 Python 패키지.
로봇의 현재 상태를 FMS 서버에 gRPC 양방향 스트리밍으로 전달하고, FMS로부터 미션 명령을 수신한다.

---

## 데이터 흐름

```
Unity (ROS-TCP)
    └─ /robot_N/odom  ──→  ros/subscriber.py  ──→  state.py  ──→  fms/grpc/builder.py  ──→  FMS 서버
                                                                                         ←─  MissionCommand
                                                                    fms/grpc/command/handler.py
                                                                        ├─ control.py   (ESTOP / RESUME)
                                                                        └─ mission.py   (CMD_MISSION → mission_state.py)
```

---

## 폴더 구조

```
giraffe_robot/
├── main.py              # ROS2 노드 진입점. 컴포넌트 조립 + spin.
├── config.py            # ROS2 파라미터(cart_id) 읽기 및 검증
├── constants.py         # 전역 상수 (CartState, ActionType, ActionResult, CommandType)
├── state.py             # RobotState - 로봇 상태 전역 공유 (위치·배터리 등, FMS로 전송)
├── mission_state.py     # MissionState - 미션 실행 상태 전역 공유 (FMS로부터 수신)
│
├── fms/                 # FMS 서버 통신 전담
│   └── grpc/
│       ├── config.py        # FMS 주소·인증키 환경변수 로드, gRPC 메타데이터 구성
│       ├── connection.py    # gRPC 채널 관리, 지수 백오프 재연결 루프
│       ├── stream.py        # ControlStream 양방향 송수신, CartStatus 송신 큐
│       ├── builder.py       # RobotState → proto CartStatus 변환
│       └── command/
│           ├── handler.py   # FMS 수신 명령 라우팅 (command_type 기준 분기)
│           ├── control.py   # CMD_ESTOP / CMD_RESUME → mission_state.estop 업데이트
│           ├── mission.py   # CMD_MISSION → mission_state 업데이트
│           └── reporter.py  # 실행 결과를 state에 기록 (회피완료·작업실패 등)
│
├── ros/                 # Unity ↔ ROS2 브릿지 (팀원 작업 영역)
│   ├── subscriber.py    # (TODO) /odom 등 구독 → state 업데이트
│   └── publisher.py     # (TODO) /cmd_vel 발행 → Unity 로봇 이동
│
└── generated/           # proto 생성 파일 (git 미포함, 아래 스크립트로 생성)
    ├── fms_pb2.py
    └── fms_pb2_grpc.py
```

---

## 시작하기

### 1. 의존성 설치

```bash
python3 -m pip install grpcio grpcio-tools protobuf
```

### 2. proto 파일 생성

```bash
bash scripts/generate_proto.sh
```

### 3. 환경변수 설정

```bash
cp .env.example .env
# .env 파일에서 FMS_ADDRESS, FMS_AUTH_KEY 입력
```

### 4. 실행

```bash
set -a && source .env && set +a
source /opt/ros/humble/setup.bash

# 단일 실행
python3 -m giraffe_robot.main --ros-args -p cart_id:=1

# N대 병렬 실행
bash scripts/start_robots.sh 10
```

---

## 로봇 네임스페이스 및 ID 매핑

| 프로세스 | ROS2 namespace | cart_id (proto int32) | Unity 로봇 |
|---------|---------------|----------------------|-----------|
| 1번     | /robot_1      | 1                    | Robot_1   |
| 2번     | /robot_2      | 2                    | Robot_2   |
| N번     | /robot_N      | N                    | Robot_N   |

---

## 팀원 작업 가이드

### 전역 상태 구조

| 파일 | 역할 | 방향 |
|------|------|------|
| `state.py` (RobotState) | 위치·배터리·카트상태 | 로봇 → FMS |
| `mission_state.py` (MissionState) | 미션 노드·진행·ESTOP | FMS → 로봇 |

### 센서 데이터 연동 (`ros/subscriber.py`)

```python
from giraffe_robot.state import RobotState

state.x   = msg.pose.pose.position.x
state.y   = msg.pose.pose.position.y
state.yaw = quat_to_yaw(msg.pose.pose.orientation)
```

### 미션 노드 실행 (`ros/publisher.py`)

```python
from giraffe_robot.mission_state import MissionState
from giraffe_robot.constants import ActionType

node = mission_state.current_node()   # 현재 실행할 노드
if node.action == ActionType.PICKUP:
    # 이동 + 리프트 제어
    ...
mission_state.node_index += 1         # 다음 노드로
```

### 상태 변경 (`constants.py` 참고)

```python
from giraffe_robot.constants import CartState, ActionResult

state.cart_state         = CartState.MOVING
state.last_action_result = ActionResult.SUCCESS
```

---

## 환경변수

| 변수 | 설명 | 예시 |
|------|------|------|
| FMS_ADDRESS  | FMS gRPC 서버 주소 (host:port) | `j14a604.p.ssafy.io:8001` |
| FMS_AUTH_KEY | FMS 서버와 공유하는 인증 키 | `your-secret-key` |

> `FMS_AUTH_KEY`는 gRPC 메타데이터 `x-auth-key` 헤더로 전송된다.
> FMS 서버(Tonic)는 인터셉터에서 이 값을 검증한다.
