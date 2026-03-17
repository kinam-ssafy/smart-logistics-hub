import os
# [핵심 안전장치] JAX가 GPU 메모리를 혼자 다 먹어치우는 것을 방지!
# 필요한 만큼만 메모리를 끌어다 쓰도록 강제 설정합니다. (유니티와 공존하기 위해 필수)
os.environ["XLA_PYTHON_CLIENT_PREALLOCATE"] = "false"
os.environ["XLA_PYTHON_CLIENT_ALLOCATOR"] = "platform"

import rclpy
from rclpy.node import Node
from sensor_msgs.msg import CompressedImage, JointState
import cv2
import numpy as np
from collections import deque
import jax
import jax.numpy as jnp
from octo.model.octo_model import OctoModel

print("Loading Octo model on Local RTX 4070... (This might take a moment)")
MODEL_PATH = "./octo_finetuned/0/default/" # WSL로 옮겨온 학습 완료 모델 폴더
model = OctoModel.load_pretrained(MODEL_PATH)
task = model.create_tasks(texts=[""])

# 추론 속도 극대화를 위한 JIT 컴파일
@jax.jit
def predict_action_jit(obs_image, rng):
    observation = {
        "image_primary": obs_image,
        "timestep_pad_mask": jnp.ones((1, 2), dtype=jnp.bool_),
        "pad_mask": jnp.ones((1, 2), dtype=jnp.bool_)
    }
    return model.sample_actions(observation, task, rng=rng)

class VLAInferenceNode(Node):
    def __init__(self):
        super().__init__('vla_inference_node')
        
        self.rng = jax.random.PRNGKey(42)
        self.image_buffer = deque(maxlen=2)
        
        # 유니티와 다이렉트 통신!
        self.subscription = self.create_subscription(
            CompressedImage,
            '/robot_01/camera_gripper/image/compressed',
            self.image_callback,
            10
        )
        self.publisher = self.create_publisher(JointState, '/robot_01/joint_cmds', 10)
        
        # 모델 워밍업 (첫 추론 랙 방지)
        self.get_logger().info("Warming up the JIT compiler...")
        dummy_img = jnp.zeros((1, 2, 256, 256, 3), dtype=jnp.float32)
        self.rng, sample_rng = jax.random.split(self.rng)
        _ = predict_action_jit(dummy_img, sample_rng)
        self.get_logger().info("Warm-up complete! Unity Inference Node is READY.")

    def image_callback(self, msg):
        # 1. 압축 이미지 디코딩
        np_arr = np.frombuffer(msg.data, np.uint8)
        cv_img = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
        cv_img = cv2.cvtColor(cv_img, cv2.COLOR_BGR2RGB)
        cv_img = cv2.resize(cv_img, (256, 256))
        
        # 2. window_size=2 유지를 위한 버퍼링
        self.image_buffer.append(cv_img)
        if len(self.image_buffer) == 1:
            self.image_buffer.append(cv_img)
            
        window_images = np.stack(self.image_buffer, axis=0)
        window_images = np.expand_dims(window_images, axis=0).astype(np.float32) / 255.0
        
        # 3. 모델 추론
        self.rng, sample_rng = jax.random.split(self.rng)
        actions = predict_action_jit(jnp.array(window_images), sample_rng)
        current_action = actions[0, -1, :] # 9차원 액션 추출
        
        # 4. JointState 발행
        joint_msg = JointState()
        joint_msg.header.stamp = self.get_clock().now().to_msg()
        joint_msg.name = [f'joint_{i}' for i in range(1, 10)]
        joint_msg.position = current_action.tolist()
        
        self.publisher.publish(joint_msg)

def main(args=None):
    rclpy.init(args=args)
    node = VLAInferenceNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()

if __name__ == '__main__':
    main()