"""
Pi0 ROS2 Inference Node
Unity 시뮬레이션 → Pi0 Policy Server → Unity 관절 제어

구조:
  1. Unity에서 카메라(base+wrist) + joint_states 수신
  2. Pi0 WebSocket 서버에 추론 요청 (action chunk: 10 x 9)
  3. Action chunk를 순차 퍼블리시 (10Hz 제어, ~2-4Hz 추론)

사용법:
  [터미널 1] Pi0 서버:
    cd /home/ddari/openpi
    XLA_PYTHON_CLIENT_PREALLOCATE=false XLA_PYTHON_CLIENT_ALLOCATOR=platform \
    uv run python scripts/serve_policy.py --port=8000 policy:checkpoint \
    --policy.config=pi0_unity_pick_place \
    --policy.dir=checkpoints/pi0_unity_pick_place/pi0_unity_test_01/19999

  [터미널 2] ROS2 브릿지:
    cd /home/ddari/robot && ros2 run ros_tcp_endpoint default_server_endpoint

  [터미널 3] 이 스크립트:
    cd /home/ddari/robot && python3 pi0_inference.py
"""

import argparse
import time
import numpy as np
import cv2
from threading import Lock

import rclpy
from rclpy.node import Node
from sensor_msgs.msg import CompressedImage, JointState

from openpi_client.websocket_client_policy import WebsocketClientPolicy

JOINT_NAMES = [
    "slot_carriage", "arm_carriage", "arm_yaw", "arm_elbow",
    "wrist_roll", "gripper_right", "gripper_left",
    "gripper_right2", "gripper_left2",
]

# 안전 범위 — 학습 데이터 norm_stats q01/q99 기반 (약간 여유)
# Subscriber가 revolute에 Rad2Deg 변환하므로, 여기선 radian 단위
ACTION_LIMITS = np.array([
    # [min, max] per joint
    [-0.05, 0.55],   # slot_carriage (meters)
    [-0.25, 0.55],   # arm_carriage (meters)
    [-0.60, 0.60],   # arm_yaw (rad, ~±34°)
    [-1.80, 1.80],   # arm_elbow (rad, ~±103°)
    [-1.00, 1.00],   # wrist_roll (rad, ~±57°)
    [-0.10, 2.20],   # gripper_right (rad)
    [-2.20, 0.10],   # gripper_left (rad)
    [-2.20, 0.10],   # gripper_right2 (rad)
    [-0.10, 2.20],   # gripper_left2 (rad)
], dtype=np.float32)

# 최대 스텝 변화량 (1스텝당 허용 변화) — 급격한 움직임 방지
MAX_DELTA = np.array([
    0.05,   # slot_carriage (m/step)
    0.05,   # arm_carriage (m/step)
    0.15,   # arm_yaw (rad/step, ~8.6°)
    0.20,   # arm_elbow (rad/step, ~11.5°)
    0.15,   # wrist_roll (rad/step)
    0.30,   # gripper_right
    0.30,   # gripper_left
    0.30,   # gripper_right2
    0.30,   # gripper_left2
], dtype=np.float32)


class Pi0InferenceNode(Node):
    def __init__(self, server_host, server_port, prompt, control_hz=10):
        super().__init__("pi0_inference_node")
        self.prompt = prompt
        self.control_hz = control_hz

        # ── Pi0 WebSocket 클라이언트 ──
        self.get_logger().info(f"Connecting to Pi0 server at {server_host}:{server_port}...")
        self.client = WebsocketClientPolicy(server_host, server_port)
        self.get_logger().info("Connected!")

        # ── 데이터 버퍼 ──
        self.lock = Lock()
        self.latest_base_image = None    # camera_scanner (224x224 uint8)
        self.latest_wrist_image = None   # camera_gripper (224x224 uint8)
        self.latest_state = None         # joint positions (9,)

        # ── Action chunk 버퍼 ──
        self.action_queue = []           # 남은 action chunk
        self.inference_count = 0
        self.publish_count = 0
        self.last_published_action = None  # delta 클램핑용

        # ── Subscribers ──
        self.create_subscription(
            CompressedImage,
            "/robot_01/camera_scanner/image/compressed",
            self._base_image_cb, 10,
        )
        self.create_subscription(
            CompressedImage,
            "/robot_01/camera_gripper/image/compressed",
            self._wrist_image_cb, 10,
        )
        self.create_subscription(
            JointState,
            "/robot_01/joint_states",
            self._joint_state_cb, 10,
        )

        # ── Publisher ──
        self.cmd_publisher = self.create_publisher(JointState, "/robot_01/joint_cmds", 10)

        # ── 제어 타이머 (10Hz) ──
        self.control_timer = self.create_timer(1.0 / control_hz, self._control_loop)

        self.get_logger().info(f"Pi0 Inference Node ready! (control={control_hz}Hz, prompt=\"{prompt}\")")

    # ══════════════════════════════════════════════════════
    #  Callbacks
    # ══════════════════════════════════════════════════════

    def _base_image_cb(self, msg):
        img = self._decode_image(msg)
        with self.lock:
            self.latest_base_image = img

    def _wrist_image_cb(self, msg):
        img = self._decode_image(msg)
        with self.lock:
            self.latest_wrist_image = img

    def _joint_state_cb(self, msg):
        with self.lock:
            self.latest_state = np.array(msg.position[:9], dtype=np.float32)

    def _decode_image(self, msg):
        np_arr = np.frombuffer(msg.data, np.uint8)
        img = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
        img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        img = cv2.resize(img, (224, 224))
        return img

    # ══════════════════════════════════════════════════════
    #  Control Loop (10Hz)
    # ══════════════════════════════════════════════════════

    def _control_loop(self):
        # Action queue가 비었으면 새로 추론
        if len(self.action_queue) == 0:
            self._run_inference()

        # Queue에 action이 있으면 하나씩 퍼블리시
        if len(self.action_queue) > 0:
            action = self.action_queue.pop(0)
            self._publish_action(action)

    def _run_inference(self):
        with self.lock:
            base_img = self.latest_base_image
            wrist_img = self.latest_wrist_image
            state = self.latest_state

        # 데이터 준비 안 됐으면 스킵
        if base_img is None or wrist_img is None or state is None:
            return

        t0 = time.time()

        try:
            result = self.client.infer({
                "observation/image": base_img,
                "observation/wrist_image": wrist_img,
                "observation/state": state,
                "prompt": self.prompt,
            })

            actions = result["actions"]  # (10, 9)

            dt_ms = (time.time() - t0) * 1000
            self.inference_count += 1

            # 디버그: raw 출력값 확인 (매 추론마다)
            raw0 = np.round(actions[0], 4).tolist()
            self.get_logger().info(
                f"Inference #{self.inference_count} | {dt_ms:.0f}ms | "
                f"state={np.round(state, 4).tolist()}"
            )
            self.get_logger().info(
                f"  raw action[0]={raw0}"
            )

            # 안전 클램핑: 범위 제한
            clamped = []
            for i in range(len(actions)):
                a = np.clip(actions[i], ACTION_LIMITS[:, 0], ACTION_LIMITS[:, 1])
                clamped.append(a)
            self.action_queue = clamped

            if self.inference_count <= 3:
                clamped0 = np.round(clamped[0], 4).tolist()
                self.get_logger().info(f"  clamped[0]={clamped0}")
        except Exception as e:
            self.get_logger().error(f"Inference error: {e}")

    def _publish_action(self, action):
        action = np.asarray(action, dtype=np.float32)

        # Delta 클램핑: 이전 액션 대비 급격한 변화 제한
        if self.last_published_action is not None:
            delta = action - self.last_published_action
            delta = np.clip(delta, -MAX_DELTA, MAX_DELTA)
            action = self.last_published_action + delta

        self.last_published_action = action.copy()

        msg = JointState()
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.name = list(JOINT_NAMES)
        msg.position = [float(v) for v in action]
        self.cmd_publisher.publish(msg)

        self.publish_count += 1


def main():
    parser = argparse.ArgumentParser(description="Pi0 ROS2 Inference Node")
    parser.add_argument("--host", type=str, default="localhost", help="Pi0 server host")
    parser.add_argument("--port", type=int, default=8000, help="Pi0 server port")
    parser.add_argument("--prompt", type=str, default="pick up the object and place it in the box")
    parser.add_argument("--hz", type=int, default=10, help="Control rate (Hz)")
    args = parser.parse_args()

    rclpy.init()
    node = Pi0InferenceNode(args.host, args.port, args.prompt, args.hz)

    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        node.get_logger().info(
            f"Shutting down. Inferences: {node.inference_count}, "
            f"Published: {node.publish_count}"
        )
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
