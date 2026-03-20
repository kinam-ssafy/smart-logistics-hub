import rclpy
from rclpy.node import Node
from sensor_msgs.msg import CompressedImage, JointState
import numpy as np
import cv2
from cv_bridge import CvBridge

# ---------------------------------------------------------
# [모듈 1] VLA 모델 추상화 클래스 (Octo Wrapper)
# 나중에 OpenVLA 등 다른 모델로 바꿔도 이 클래스만 교체하면 됨
# ---------------------------------------------------------

"""
나중에 Nav2나 리프트 제어기 등 다른 모듈과 쉽게 결합할 수 있도록, 클래스(Class)를 분리하여 고도의 추상화와 모듈화를 적용
이 코드는 WSL 환경에서 돌아가며, 유니티의 카메라 이미지를 받아 Octo 모델로 계산한 뒤 관절 명령을 유니티로 다시 쏴주는 역할
"""


class VLAModelWrapper:
    def __init__(self, model_path: str = "octo-small"):
        self.model_name = model_path
        self.is_loaded = False
        self.load_model()

    def load_model(self):
        print(f"[VLAModel] Loading {self.model_name}...")
        # 실제 Octo 모델 로딩 코드 (예: octo.OctoModel.load_pretrained(model_path))
        # self.model = OctoModel.load_pretrained(self.model_name)
        self.is_loaded = True
        print(f"[VLAModel] Model loaded successfully.")

    def predict_action(self, image_np: np.ndarray, instruction: str) -> np.ndarray:
        """
        카메라 이미지와 텍스트 명령을 받아 7개의 관절값 배열을 반환
        """
        if not self.is_loaded:
            return np.zeros(7)
        
        # 실제 Octo 추론 로직 (예시)
        # obs = {"image_primary": image_np}
        # task = self.model.create_tasks(texts=[instruction])
        # action = self.model.sample_actions(obs, task)
        
        # [임시] 테스트용 더미 액션 (arm_yaw, arm_elbow, wrist_roll, grip...)
        dummy_action = np.array([0.5, -1.0, 0.0, 0.0, 0.0, 0.0, 0.0]) 
        return dummy_action

# ---------------------------------------------------------
# [모듈 2] ROS2 통신 노드 (State Machine 연동 대비)
# ---------------------------------------------------------
class VLAInferenceNode(Node):
    def __init__(self):
        super().__init__('vla_inference_node')
        
        # 1. 의존성 주입 (AI 모델 장착)
        self.vla_model = VLAModelWrapper("octo-small")
        self.bridge = CvBridge()
        
        # 2. 현재 작업 상태 (나중에 State Machine과 연동)
        self.current_task = "pick up the red cube"
        self.is_manipulating = True # Nav2나 리프트 이동 중에는 False로 꺼둠 (리소스 절약)

        # 3. Subscriber (눈: 유니티 카메라)
        self.create_subscription(
            CompressedImage,
            '/robot_01/camera_gripper/image/compressed',
            self.image_callback,
            10
        )
        
        # 4. Publisher (근육: 유니티 관절 제어)
        self.action_pub = self.create_publisher(
            JointState,
            '/robot_01/joint_cmds',
            10
        )
        
        self.get_logger().info("VLA Inference Node is Ready.")

    def image_callback(self, msg: CompressedImage):
        # 이동 중이거나 리프트 상승 중일 때는 VLA 추론을 돌리지 않음 (최적화)
        if not self.is_manipulating:
            return

        # 1. ROS 이미지 -> OpenCV -> NumPy 배열 변환
        cv_img = self.bridge.compressed_imgmsg_to_cv2(msg, desired_encoding="rgb8")
        
        # 2. AI 모델 추론 (액션 값 도출)
        action_array = self.vla_model.predict_action(cv_img, self.current_task)
        
        # 3. 결과를 ROS2 JointState 메시지로 변환하여 유니티로 전송
        self.publish_action(action_array)

    def publish_action(self, action_array: np.ndarray):
        joint_msg = JointState()
        joint_msg.header.stamp = self.get_clock().now().to_msg()
        # 주의: 배열의 크기와 순서는 유니티의 C# 스크립트와 맞춰야 합니다.
        joint_msg.name = ['arm_yaw', 'arm_elbow', 'wrist_roll', 'gripper_right', 'gripper_left']
        joint_msg.position = action_array.tolist()
        
        self.action_pub.publish(joint_msg)

# ---------------------------------------------------------
# [실행단]
# ---------------------------------------------------------
def main(args=None):
    rclpy.init(args=args)
    node = VLAInferenceNode()
    
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        node.get_logger().info("Shutting down VLA node...")
    finally:
        node.destroy_node()
        rclpy.shutdown()

if __name__ == '__main__':
    main()