# giraffe_robot

Unity 디지털 트윈 환경에서 개별 로봇을 구동하는 ROS2 Python 패키지.
로봇의 현재 상태를 FMS 서버에 gRPC 양방향 스트리밍으로 전달하고, FMS로부터 미션 명령을 수신한다.

---

## 데이터 흐름

```
Unity (ROS-TCP)
    └─ /robot_N/odom  ──→  ros/subscriber.py  ──→  state.py  ──→  fms/grpc/builder.py  ──→  FMS 서버
                                                                                         ←─  MissionCommand
                                                                    fms/command/handler.py
                                                                        ├─ control.py   (ESTOP / RESUME)
                                                                        └─ mission.py   (CMD_MISSION)
```

---

## 폴더 구조

```
giraffe_robot/
├── main.py            # ROS2 노드 진입점. 컴포넌트 조립 + spin.
├── config.py          # ROS2 파라미터(cart_id, fms_address) 읽기 및 검증
├── state.py           # 로봇 내부 상태 단일 데이터 소스 (위치·배터리·미션 진행)
├── constants.py       # 전역 상수 (CartState, ActionType, ActionResult, CommandType)
│
├── fms/               # FMS 서버 통신 전담. 팀원이 직접 건드릴 필요 없음.
│   ├── grpc/
│   │   ├── config.py      # FMS 주소·인증키 환경변수 로드, gRPC 메타데이터 구성
│   │   ├── connection.py  # gRPC 채널 관리, 지수 백오프 재연결 루프
│   │   ├── stream.py      # ControlStream 양방향 송수신, CartStatus 송신 큐
│   │   └── builder.py     # RobotState → proto CartStatus 변환 (순수 함수)
│   └── command/
│       ├── handler.py     # FMS 수신 명령 라우팅 입구 (command_type 기준 분기)
│       ├── control.py     # CMD_ESTOP / CMD_RESUME 처리
│       ├── mission.py     # CMD_MISSION 처리 → mission_runner 위임 (TODO)
│       └── reporter.py    # 로봇 내부 판단 결과를 state에 기록 (회피완료·작업실패 등)
│
├── ros/               # Unity ↔ ROS2 브릿지. 팀원 작업 영역.
│   ├── subscriber.py  # (TODO) /odom 등 구독 → state 업데이트
│   └── publisher.py   # (TODO) /cmd_vel 발행 → Unity 로봇 이동
│
├── generated/         # proto 생성 파일 (git 미포함, 아래 스크립트로 생성)
│   ├── fms_pb2.py
│   └── fms_pb2_grpc.py
│
└── scripts/
    ├── generate_proto.sh   # proto → Python 코드 생성
    └── start_robots.sh     # 로봇 N대 병렬 기동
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

로봇 N대를 띄울 경우 각 프로세스는 고유한 namespace와 cart_id를 가진다.

| 프로세스 | ROS2 namespace | cart_id (proto int32) | Unity 로봇 |
|---------|---------------|----------------------|-----------|
| 1번     | /robot_1      | 1                    | Robot_1   |
| 2번     | /robot_2      | 2                    | Robot_2   |
| N번     | /robot_N      | N                    | Robot_N   |

---

## 팀원 작업 가이드

### 로봇 센서 데이터 연동 (`ros/subscriber.py`)

Unity가 발행하는 ROS2 토픽을 구독해서 `state`에 업데이트하기만 하면
FMS로의 전송은 자동으로 처리된다.

```python
from giraffe_robot.state import RobotState

# 예시: /odom 구독 후 위치 업데이트
state.x   = msg.pose.pose.position.x
state.y   = msg.pose.pose.position.y
state.yaw = quat_to_yaw(msg.pose.pose.orientation)
```

### 상태 변경 (`constants.py` 참고)

```python
from giraffe_robot.constants import CartState, ActionResult

state.cart_state          = CartState.MOVING
state.last_action_result  = ActionResult.SUCCESS
```

### 미션 실행 (`fms/command/mission.py`)

FMS로부터 `MissionCommand`를 수신하면 `mission.py`의 `handle()`이 호출된다.
`cmd.nodes` 배열을 순서대로 실행하는 `mission_runner` 연결이 필요하다. (TODO)

---

## 환경변수

| 변수           | 설명                        | 예시                              |
|---------------|-----------------------------|---------------------------------|
| FMS_ADDRESS   | FMS gRPC 서버 주소 (host:port) | `j14a604.p.ssafy.io:8001`       |
| FMS_AUTH_KEY  | FMS 서버와 공유하는 인증 키      | `your-secret-key`               |

> `FMS_AUTH_KEY`는 gRPC 메타데이터 `x-auth-key` 헤더로 전송된다.
> FMS 서버(Tonic)는 인터셉터에서 이 값을 검증한다.
