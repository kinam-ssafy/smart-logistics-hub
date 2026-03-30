"""
수집된 에피소드 데이터를 Pi0 학습용 LeRobot 데이터셋으로 변환

사용법:
  cd /home/ddari/openpi
  uv run /home/ddari/robot/convert_to_lerobot.py \
      --data_dir /home/ddari/pi0_data \
      --repo_name unity_pick_place

저장 위치: ~/.cache/huggingface/lerobot/unity_pick_place/
"""

import os
import json
import shutil
import argparse

import cv2
import numpy as np
from lerobot.common.datasets.lerobot_dataset import HF_LEROBOT_HOME, LeRobotDataset


def main(data_dir: str, repo_name: str, push_to_hub: bool = False):
    full_repo = f"ddari/{repo_name}"
    output_path = HF_LEROBOT_HOME / full_repo

    # 기존 데이터셋 정리
    if output_path.exists():
        print(f"Removing existing dataset at {output_path}")
        shutil.rmtree(output_path)

    # 에피소드 디렉토리 찾기
    episode_dirs = sorted(
        [
            os.path.join(data_dir, d)
            for d in os.listdir(data_dir)
            if d.startswith("episode_")
        ]
    )

    if not episode_dirs:
        print(f"No episodes found in {data_dir}")
        return

    # 첫 에피소드에서 차원 정보 확인
    sample_meta = json.load(
        open(os.path.join(episode_dirs[0], "metadata.json"))
    )
    state_dim = sample_meta["state_dim"]
    action_dim = sample_meta["action_dim"]
    fps = sample_meta["fps"]

    print(f"Found {len(episode_dirs)} episodes")
    print(f"state_dim={state_dim}, action_dim={action_dim}, fps={fps}")

    # LeRobot 데이터셋 생성
    # Pi0 DROID config 기준: state=8 (joint7 + gripper1), action=8
    dataset = LeRobotDataset.create(
        repo_id=full_repo,
        robot_type="unity_robot",
        fps=fps,
        features={
            "image": {
                "dtype": "image",
                "shape": (224, 224, 3),
                "names": ["height", "width", "channel"],
            },
            "wrist_image": {
                "dtype": "image",
                "shape": (224, 224, 3),
                "names": ["height", "width", "channel"],
            },
            "state": {
                "dtype": "float32",
                "shape": (state_dim,),
                "names": ["state"],
            },
            "actions": {
                "dtype": "float32",
                "shape": (action_dim,),
                "names": ["actions"],
            },
        },
        image_writer_threads=4,
        image_writer_processes=2,
    )

    total_frames = 0

    for ep_dir in episode_dirs:
        meta = json.load(open(os.path.join(ep_dir, "metadata.json")))
        states = np.load(os.path.join(ep_dir, "states.npy"))
        actions = np.load(os.path.join(ep_dir, "actions.npy"))
        n_frames = meta["n_frames"]
        task = meta["task"]

        base_img_dir = os.path.join(ep_dir, "base_images")
        wrist_img_dir = os.path.join(ep_dir, "wrist_images")

        for i in range(n_frames):
            base_img = cv2.imread(os.path.join(base_img_dir, f"{i:05d}.png"))
            base_img = cv2.cvtColor(base_img, cv2.COLOR_BGR2RGB)

            wrist_img = cv2.imread(os.path.join(wrist_img_dir, f"{i:05d}.png"))
            wrist_img = cv2.cvtColor(wrist_img, cv2.COLOR_BGR2RGB)

            dataset.add_frame(
                {
                    "image": base_img,
                    "wrist_image": wrist_img,
                    "state": states[i].astype(np.float32),
                    "actions": actions[i].astype(np.float32),
                    "task": task,
                }
            )

        dataset.save_episode()
        total_frames += n_frames
        print(
            f"  Converted {os.path.basename(ep_dir)}: "
            f'{n_frames} frames, task="{task}"'
        )

    print(f"\nDone! Total: {len(episode_dirs)} episodes, {total_frames} frames")
    print(f"Dataset saved to: {output_path}")

    if push_to_hub:
        dataset.push_to_hub(
            tags=["unity", "pick_place", "pi0"],
            private=False,
            push_videos=True,
            license="apache-2.0",
        )
        print("Pushed to HuggingFace Hub!")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Convert collected episodes to LeRobot format for Pi0 training"
    )
    parser.add_argument(
        "--data_dir",
        type=str,
        default="/home/ddari/pi0_data",
        help="Directory with collected episode_XXXX folders",
    )
    parser.add_argument(
        "--repo_name",
        type=str,
        default="unity_pick_place",
        help="Name for the LeRobot dataset",
    )
    parser.add_argument(
        "--push_to_hub",
        action="store_true",
        help="Push dataset to HuggingFace Hub",
    )
    args = parser.parse_args()
    main(args.data_dir, args.repo_name, args.push_to_hub)
