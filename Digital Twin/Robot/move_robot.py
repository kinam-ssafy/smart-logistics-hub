import rclpy
from rclpy.node import Node
from std_msgs.msg import String
import json

class RobotCommander(Node):
    def __init__(self):
        super().__init__('robot_commander')
        # 1. 유니티로 명령 쏘기 (Publisher)
        self.publisher_ = self.create_publisher(String, 'robot_command', 10)
        # 2. 유니티에서 상태 받기 (Subscriber)
        self.subscription = self.create_subscription(String, 'robot_state', self.state_callback, 10)
        
        self.timer = self.create_timer(3.0, self.send_command) 
        self.step = 0

    def state_callback(self, msg):
        # 유니티에서 날아온 JSON 상태 데이터를 파이썬 딕셔너리로 변환
        state = json.loads(msg.data)
        
        # 데이터가 너무 많으면 터미널이 어지러우니, '어깨(a2)' 각도만 대표로 출력
        self.get_logger().info(f'🔄 [상태 피드백] 현재 어깨 각도: {state["a2"]:.2f}도')

    def send_command(self):
        if self.step % 3 == 0:
            cmd_data = {"a1": 0.0, "a2": 45.0, "a3": 30.0, "a4": 0.0, "a5": -30.0, "a6": 0.0, "grip": 0.025}
            self.get_logger().info('\n🤖 명령 1: 물건 집기 포즈 (목표 A2: 45도)')
        elif self.step % 3 == 1:
            cmd_data = {"a1": 0.0, "a2": 0.0, "a3": 0.0, "a4": 0.0, "a5": -90.0, "a6": 0.0, "grip": 0.025}
        else:
            cmd_data = {"a1": 90.0, "a2": 0.0, "a3": -30.0, "a4": 0.0, "a5": 45.0, "a6": 0.0, "grip": -0.01}
            self.get_logger().info('\n🤖 명령 2: 들어 올리기 포즈 (목표 A2: 0도)')

        msg = String()
        msg.data = json.dumps(cmd_data)
        self.publisher_.publish(msg)
        self.step += 1

def main(args=None):
    rclpy.init(args=args)
    node = RobotCommander()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()

if __name__ == '__main__':
    main()
