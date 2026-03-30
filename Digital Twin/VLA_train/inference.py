import os
os.environ["XLA_PYTHON_CLIENT_PREALLOCATE"] = "false"
os.environ["XLA_PYTHON_CLIENT_ALLOCATOR"] = "platform"

import rclpy
from rclpy.node import Node
from sensor_msgs.msg import CompressedImage, JointState
import cv2
import numpy as np
from collections import deque
import json

import jax
import jax.numpy as jnp
import flax.serialization
from octo.model.octo_model import OctoModel
from octo.model.octo_module import OctoModule
from octo.utils.spec import ModuleSpec

print("Loading Octo model on Local RTX 4070...")
MODEL_PATH = "/home/ddari/octo_finetuned/"

# ── Step 1: Load config ──
with open(os.path.join(MODEL_PATH, "config.json"), "r") as f:
    config = json.load(f)
if "pred_horizon" in config["model"]["heads"]["action"]["kwargs"]:
    config["model"]["heads"]["action"]["kwargs"]["action_horizon"] = (
        config["model"]["heads"]["action"]["kwargs"].pop("pred_horizon")
    )

# ── Step 2: Load example_batch ──
with open(os.path.join(MODEL_PATH, "example_batch.msgpack"), "rb") as f:
    example_batch = flax.serialization.msgpack_restore(f.read())
if "tasks" in example_batch:
    example_batch["task"] = example_batch.pop("tasks")

# ── Step 3: Load dataset_statistics (역정규화용) ──
stats_path = os.path.join(MODEL_PATH, "dataset_statistics.json")
with open(stats_path, "r") as f:
    dataset_statistics = json.load(f)

if dataset_statistics is not None and "action" in dataset_statistics:
    action_mean = np.array(dataset_statistics["action"]["mean"], dtype=np.float32)
    action_std = np.array(dataset_statistics["action"]["std"], dtype=np.float32)
    USE_DENORM = True
    print(f"Action denormalization ON: mean={action_mean.round(3)}, std={action_std.round(3)}")
else:
    USE_DENORM = False
    print("Action denormalization OFF (no dataset_statistics)")

# OctoModel 내부에 넘길 때는 None 처리
dataset_statistics_for_model = None
if dataset_statistics is not None and isinstance(dataset_statistics, dict) and "action" in dataset_statistics:
    dataset_statistics_for_model = jax.tree_map(
        np.array, dataset_statistics, is_leaf=lambda x: not isinstance(x, dict)
    )

# ── Step 4: Create model module ──
module = OctoModule.create(**config["model"])
if "timestep_pad_mask" not in example_batch["observation"]:
    example_batch["observation"]["timestep_pad_mask"] = example_batch["observation"]["pad_mask"]

# ── Step 5: Load checkpoint via flax msgpack (bypass orbax) ──
print("Loading checkpoint via flax msgpack...")
with open(os.path.join(MODEL_PATH, "0", "default", "checkpoint"), "rb") as f:
    params = flax.serialization.msgpack_restore(f.read())
print(f"Loaded params with {len(jax.tree_util.tree_leaves(params))} leaves")

# ── Step 6: Build text processor ──
if config["text_processor"] is not None:
    text_processor = ModuleSpec.instantiate(config["text_processor"])()
else:
    text_processor = None

# ── Step 7: Construct OctoModel ──
model = OctoModel(
    module=module,
    params=params,
    text_processor=text_processor,
    example_batch=example_batch,
    config=config,
    dataset_statistics=dataset_statistics_for_model,
)
print("Model loaded successfully!")
task = model.create_tasks(texts=[""])

@jax.jit
def predict_action_jit(obs_image, rng):
    observation = {
        "image_primary": obs_image,
        "timestep_pad_mask": jnp.ones((1, 2), dtype=jnp.bool_),
        "pad_mask": jnp.ones((1, 2), dtype=jnp.bool_)
    }
    return model.sample_actions(observation, task, rng=rng)

JOINT_NAMES = [
    'slot_carriage', 'arm_carriage', 'arm_yaw', 'arm_elbow',
    'wrist_roll', 'gripper_right', 'gripper_left',
    'gripper_right2', 'gripper_left2'
]

class VLAInferenceNode(Node):
    def __init__(self):
        super().__init__('vla_inference_node')
        self.rng = jax.random.PRNGKey(42)
        self.image_buffer = deque(maxlen=2)
        self.inference_count = 0

        self.subscription = self.create_subscription(
            CompressedImage,
            '/robot_01/camera_gripper/image/compressed',
            self.image_callback, 10)
        self.publisher = self.create_publisher(JointState, '/robot_01/joint_cmds', 10)

        self.get_logger().info("Warming up JIT compiler...")
        dummy_img = jnp.zeros((1, 2, 256, 256, 3), dtype=jnp.float32)
        self.rng, sample_rng = jax.random.split(self.rng)
        _ = predict_action_jit(dummy_img, sample_rng)
        self.get_logger().info("Warm-up complete! Unity Inference Node is READY.")

    def image_callback(self, msg):
        np_arr = np.frombuffer(msg.data, np.uint8)
        cv_img = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
        cv_img = cv2.cvtColor(cv_img, cv2.COLOR_BGR2RGB)
        cv_img = cv2.resize(cv_img, (256, 256))

        self.image_buffer.append(cv_img)
        if len(self.image_buffer) == 1:
            self.image_buffer.append(cv_img)

        window_images = np.stack(self.image_buffer, axis=0)
        window_images = np.expand_dims(window_images, axis=0).astype(np.float32) / 255.0

        self.rng, sample_rng = jax.random.split(self.rng)
        actions = predict_action_jit(jnp.array(window_images), sample_rng)
        raw_action = np.array(actions[0, -1, :])

        # ── 역정규화: 학습 시 (x - mean) / std → 추론 시 x * std + mean ──
        if USE_DENORM:
            raw_action = raw_action * action_std + action_mean

        joint_msg = JointState()
        joint_msg.header.stamp = self.get_clock().now().to_msg()
        joint_msg.name = JOINT_NAMES
        joint_msg.position = raw_action.tolist()
        self.publisher.publish(joint_msg)

        self.inference_count += 1
        if self.inference_count % 100 == 0:
            self.get_logger().info(
                f"Inference #{self.inference_count} | "
                f"action[:5]={np.round(raw_action[:5], 3).tolist()}"
            )

def main(args=None):
    rclpy.init(args=args)
    node = VLAInferenceNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        node.get_logger().info(f"Shutting down. Total inferences: {node.inference_count}")
    finally:
        node.destroy_node()
        rclpy.shutdown()

if __name__ == '__main__':
    main()
