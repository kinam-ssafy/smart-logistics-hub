"""
Pi0 Fine-tuning 데이터 수집 노드
Unity(ROS2) 시뮬레이션에서 텔레오퍼레이션 데이터를 수집하여 로컬에 저장

수집 항목:
- base_image: camera_scanner (외부 시점, 224x224)
- wrist_image: camera_gripper (그리퍼 시점, 224x224)
- state: 조인트 위치 (joint_position + gripper)
- action: 텔레오퍼레이션 명령 (조인트 목표값)
- prompt: 작업 지시문

사용법:
  [1] Unity 시뮬 + ROS-TCP-Endpoint 실행
  [2] 텔레오퍼레이션으로 작업 수행하며 데이터 수집:
      python3 collect_pi0_data.py --task "pick up object and place in box" --save_dir /home/ddari/pi0_data
  [3] R: 녹화 시작/중지, S: 에피소드 저장, Q: 종료
"""

import os
import argparse
import json
import time
import numpy as np
import cv2
from collections import deque

import rclpy
from rclpy.node import Node
from sensor_msgs.msg import CompressedImage, JointState
from threading import Lock


class DataCollectorNode(Node):
    def __init__(self, task_prompt, save_dir, fps=10):
        super().__init__("pi0_data_collector")
        self.task_prompt = task_prompt
        self.save_dir = save_dir
        self.target_fps = fps
        self.dt = 1.0 / fps

        os.makedirs(save_dir, exist_ok=True)

        # 데이터 버퍼
        self.lock = Lock()
        self.latest_base_image = None
        self.latest_wrist_image = None
        self.latest_joint_state = None
        self.prev_joint_state = None  # action = state[t+1] 방식용

        # 에피소드 관리
        self.episode_data = []
        self.episode_count = len(
            [d for d in os.listdir(save_dir) if d.startswith("episode_")]
        )
        self.recording = False
        self.total_frames = 0

        # === Subscribers ===
        # 외부 카메라 (base view)
        self.create_subscription(
            CompressedImage,
            "/robot_01/camera_scanner/image/compressed",
            self._base_image_cb,
            10,
        )

        # 그리퍼 카메라 (wrist view)
        self.create_subscription(
            CompressedImage,
            "/robot_01/camera_gripper/image/compressed",
            self._wrist_image_cb,
            10,
        )

        # 현재 조인트 상태 (state + action 소스)
        # action = state[t+1] 방식: 별도의 joint_cmds 토픽 불필요
        self.create_subscription(
            JointState, "/robot_01/joint_states", self._joint_state_cb, 10
        )

        # 수집 타이머
        self.timer = self.create_timer(self.dt, self._collect_frame)

        self.get_logger().info("=== Pi0 Data Collector ===")
        self.get_logger().info(f'Task: "{task_prompt}"')
        self.get_logger().info(f"Save dir: {save_dir}")
        self.get_logger().info(f"FPS: {fps}")
        self.get_logger().info(f"Existing episodes: {self.episode_count}")
        self.get_logger().info("Keys: R=record/pause, S=save episode, Q=quit")

    # === Callbacks ===
    def _base_image_cb(self, msg):
        np_arr = np.frombuffer(msg.data, np.uint8)
        img = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
        img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        img = cv2.resize(img, (224, 224))
        with self.lock:
            self.latest_base_image = img

    def _wrist_image_cb(self, msg):
        np_arr = np.frombuffer(msg.data, np.uint8)
        img = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
        img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        img = cv2.resize(img, (224, 224))
        with self.lock:
            self.latest_wrist_image = img

    def _joint_state_cb(self, msg):
        with self.lock:
            new_state = np.array(msg.position[:9], dtype=np.float32)
            self.prev_joint_state = self.latest_joint_state
            self.latest_joint_state = new_state

    # === 프레임 수집 ===
    def _collect_frame(self):
        if not self.recording:
            return

        with self.lock:
            base_img = self.latest_base_image
            wrist_img = self.latest_wrist_image
            state = self.prev_joint_state   # state[t]
            action = self.latest_joint_state  # state[t+1] = action[t]

        if wrist_img is None:
            return
        if state is None or action is None:
            return
        # scanner 미사용 시 검정 더미 이미지 (학습에서 image_mask로 비활성화됨)
        if base_img is None:
            base_img = np.zeros((224, 224, 3), dtype=np.uint8)

        frame = {
            "base_image": base_img.copy(),
            "wrist_image": wrist_img.copy(),
            "state": state.copy(),
            "action": action.copy(),  # action = 다음 시점의 관절 위치 (absolute position target)
            "timestamp": time.time(),
        }
        self.episode_data.append(frame)
        self.total_frames += 1

        if len(self.episode_data) % 50 == 0:
            self.get_logger().info(
                f"Recording... frames={len(self.episode_data)} | "
                f"state={state[:4].round(3).tolist()}..."
            )

    # === 에피소드 저장 ===
    def save_episode(self):
        if not self.episode_data:
            self.get_logger().warn("No data to save!")
            return

        ep_name = f"episode_{self.episode_count:04d}"
        ep_dir = os.path.join(self.save_dir, ep_name)
        os.makedirs(ep_dir, exist_ok=True)

        n_frames = len(self.episode_data)
        states = np.stack([f["state"] for f in self.episode_data])
        actions = np.stack([f["action"] for f in self.episode_data])

        # 이미지 저장
        img_base_dir = os.path.join(ep_dir, "base_images")
        img_wrist_dir = os.path.join(ep_dir, "wrist_images")
        os.makedirs(img_base_dir, exist_ok=True)
        os.makedirs(img_wrist_dir, exist_ok=True)

        for i, frame in enumerate(self.episode_data):
            cv2.imwrite(
                os.path.join(img_base_dir, f"{i:05d}.png"),
                cv2.cvtColor(frame["base_image"], cv2.COLOR_RGB2BGR),
            )
            cv2.imwrite(
                os.path.join(img_wrist_dir, f"{i:05d}.png"),
                cv2.cvtColor(frame["wrist_image"], cv2.COLOR_RGB2BGR),
            )

        # 메타데이터
        metadata = {
            "task": self.task_prompt,
            "n_frames": n_frames,
            "fps": self.target_fps,
            "state_dim": int(states.shape[1]),
            "action_dim": int(actions.shape[1]),
            "timestamp_start": self.episode_data[0]["timestamp"],
            "timestamp_end": self.episode_data[-1]["timestamp"],
            "duration_sec": self.episode_data[-1]["timestamp"]
            - self.episode_data[0]["timestamp"],
        }

        np.save(os.path.join(ep_dir, "states.npy"), states)
        np.save(os.path.join(ep_dir, "actions.npy"), actions)
        with open(os.path.join(ep_dir, "metadata.json"), "w") as f:
            json.dump(metadata, f, indent=2)

        self.get_logger().info(
            f"Saved {ep_name}: {n_frames} frames, "
            f'{metadata["duration_sec"]:.1f}s, '
            f"state_dim={states.shape[1]}, action_dim={actions.shape[1]}"
        )

        self.episode_count += 1
        self.episode_data = []

    def toggle_recording(self):
        self.recording = not self.recording
        status = "RECORDING" if self.recording else "PAUSED"
        self.get_logger().info(
            f">>> {status} (episode frames: {len(self.episode_data)})"
        )


def main():
    parser = argparse.ArgumentParser(description="Pi0 Training Data Collector")
    parser.add_argument(
        "--task",
        type=str,
        default="pick up the object and place it in the box",
        help="Task prompt for this data collection session",
    )
    parser.add_argument(
        "--save_dir",
        type=str,
        default="/home/ddari/pi0_data",
        help="Directory to save collected episodes",
    )
    parser.add_argument("--fps", type=int, default=10, help="Target collection FPS")
    parser.add_argument(
        "--auto",
        type=int,
        default=0,
        help="Auto mode: record N seconds per episode, then save. 0=manual (keyboard)",
    )
    parser.add_argument(
        "--episodes",
        type=int,
        default=1,
        help="Number of episodes to collect in auto mode",
    )
    args = parser.parse_args()

    rclpy.init()
    node = DataCollectorNode(args.task, args.save_dir, args.fps)

    if args.auto > 0:
        # === 자동 수집 모드 ===
        import time

        node.get_logger().info(
            f"AUTO MODE: {args.episodes} episodes x {args.auto}s each"
        )
        # 토픽 연결 대기
        node.get_logger().info("Waiting for topics...")
        for _ in range(50):
            rclpy.spin_once(node, timeout_sec=0.1)
        node.get_logger().info("Starting collection...")

        try:
            for ep in range(args.episodes):
                node.recording = True
                node.get_logger().info(
                    f"Episode {ep+1}/{args.episodes} - recording {args.auto}s..."
                )
                t0 = time.time()
                while time.time() - t0 < args.auto and rclpy.ok():
                    rclpy.spin_once(node, timeout_sec=0.05)
                node.recording = False
                node.save_episode()
        except KeyboardInterrupt:
            if node.episode_data:
                node.save_episode()
        finally:
            node.get_logger().info(f"Total frames collected: {node.total_frames}")
            node.destroy_node()
            rclpy.shutdown()
    else:
        # === 키보드 수동 모드 ===
        import sys
        import select
        import termios
        import tty

        old_settings = termios.tcgetattr(sys.stdin)

        try:
            tty.setcbreak(sys.stdin.fileno())
            while rclpy.ok():
                rclpy.spin_once(node, timeout_sec=0.05)

                if select.select([sys.stdin], [], [], 0)[0]:
                    key = sys.stdin.read(1).lower()
                    if key == "r":
                        node.toggle_recording()
                    elif key == "s":
                        node.recording = False
                        node.save_episode()
                    elif key == "q":
                        if node.episode_data:
                            node.save_episode()
                        break
        except KeyboardInterrupt:
            if node.episode_data:
                node.save_episode()
        finally:
            termios.tcsetattr(sys.stdin, termios.TCSADRAIN, old_settings)
            node.get_logger().info(f"Total frames collected: {node.total_frames}")
            node.destroy_node()
            rclpy.shutdown()


if __name__ == "__main__":
    main()
