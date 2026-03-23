import rclpy
from rclpy.node import Node
from std_msgs.msg import String
from sensor_msgs.msg import Image, CompressedImage
import numpy as np
import cv2
import json
import time
from enum import Enum

class State(Enum):
    CALIBRATE  = "CALIBRATE"
    READY      = "READY"
    ALIGN      = "ALIGN"
    APPROACH   = "APPROACH"
    PRE_GRASP  = "PRE_GRASP"
    GRASP      = "GRASP"
    LIFT       = "LIFT"
    PLACE      = "PLACE"
    DROP       = "DROP"
    RETURN     = "RETURN"

class PickAndPlaceNode(Node):
    def __init__(self):
        super().__init__('pick_and_place')

        self.OPEN_GRIP = 0.0   
        self.CLOSE_GRIP = 0.015 # 진짜 물리 마찰력을 위한 양수 값

        self.VIEW_POSE = {
            'a1': 0.0, 'a2': 0.0, 'a3': 0.0,
            'a4': 0.0, 'a5': -90.0, 'a6': 0.0,
            'grip': self.OPEN_GRIP
        }

        self.LIFT_POSE = {
            'a1': 0.0, 'a2': 0.0, 'a3': 0.0,
            'a4': 0.0, 'a5': -90.0, 'a6': 0.0,
            'grip': self.CLOSE_GRIP
        }

        self.PLACE_POSE = {
            'a1': 90.0, 'a2': -30.0, 'a3': -20.0,
            'a4': 0.0, 'a5': -40.0, 'a6': 0.0,
            'grip': self.OPEN_GRIP
        }

        self.ALIGN_TOLERANCE_X = 30
        self.A1_GAIN = 0.02
        self.A5_Y_GAIN = 0.10

        # 💡 [속도 UP] 하강 보폭을 기존보다 약 1.5~2배 늘렸습니다! (더 빨리 집으러 감)
        self.A2_BASE_STEP = -3.5  # 기존 -2.0
        self.A3_BASE_STEP = -2.5  # 기존 -1.5
        self.A2_GRASP_STEP = -1.0 # 기존 -0.5
        self.A3_GRASP_STEP = -0.8 # 기존 -0.4

        self.PRE_GRASP_DEPTH = None
        self.GRASP_DEPTH     = None
        self.calibrated = False
        self.calib_target_depths = []

        self.state = State.CALIBRATE
        self.center_depth_mm = 9999
        self.target_depth_mm = 9999
        self.error_x = 0.0
        self.error_y = 0.0
        self.target_detected = False
        self.is_grasping = False
        self.object_in_zone = False
        self.current_robot_state = {}
        self.current_cmd = dict(self.VIEW_POSE)
        self.state_enter_time = time.time()

        self.prev_target_depth = 9999
        self.depth_stall_count = 0
        self.depth_img = None
        self.target_mask = None

        self.cmd_pub = self.create_publisher(String, 'robot_command', 10)
        self.create_subscription(Image, 'gripper_camera/depth', self.depth_callback, 10)
        self.create_subscription(CompressedImage, 'gripper_camera/compressed', self.color_callback, 10)
        self.create_subscription(String, 'robot_state', self.robot_state_callback, 10)
        self.create_subscription(String, 'grasp_state', self.grasp_state_callback, 10)
        self.timer = self.create_timer(0.2, self.main_loop)

        self.get_logger().info('=' * 60)
        self.get_logger().info('🏭 Pick & Place v11 - 스무스 무빙 & 하강 속도 최적화')
        self.get_logger().info('=' * 60)

    # 💡 [새로운 마법] 목표 자세까지 한 번에 안 가고 0.2초마다 찔끔씩 부드럽게 이동하는 함수!
    def smooth_move(self, target_pose, max_step):
        reached = True
        for joint in ['a1', 'a2', 'a3', 'a4', 'a5', 'a6']:
            diff = target_pose[joint] - self.current_cmd[joint]
            if abs(diff) > max_step:
                self.current_cmd[joint] += max_step * (1 if diff > 0 else -1)
                reached = False
            else:
                self.current_cmd[joint] = target_pose[joint]
        
        self.current_cmd['grip'] = target_pose['grip']
        return reached

    def compensate_camera(self):
        a2 = self.current_cmd.get('a2', 0.0)
        a3 = self.current_cmd.get('a3', 0.0)
        base_a5 = -90.0 - a2 - a3
        y_correction = 0.0
        if self.target_detected:
            y_correction = -self.error_y * self.A5_Y_GAIN
            y_correction = max(-30.0, min(30.0, y_correction))
        self.current_cmd['a5'] = base_a5 + y_correction

    def get_descent_speed(self):
        abs_ey = abs(self.error_y)
        if abs_ey < 60: return 1.0
        elif abs_ey < 120: return 0.5
        elif abs_ey < 180: return 0.25
        else: return 0.0

    def depth_callback(self, msg):
        depth_arr = np.frombuffer(msg.data, dtype=np.uint16)
        self.depth_img = depth_arr.reshape((msg.height, msg.width))
        cy, cx = msg.height // 2, msg.width // 2
        roi = self.depth_img[cy-2:cy+3, cx-2:cx+3]
        self.center_depth_mm = int(np.mean(roi))

    def color_callback(self, msg):
        np_arr = np.frombuffer(msg.data, np.uint8)
        image = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
        if image is None: return

        hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
        mask1 = cv2.inRange(hsv, np.array([0, 120, 70]), np.array([10, 255, 255]))
        mask2 = cv2.inRange(hsv, np.array([170, 120, 70]), np.array([180, 255, 255]))
        mask = mask1 + mask2

        contours, _ = cv2.findContours(mask, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)
        if contours:
            largest = max(contours, key=cv2.contourArea)
            if cv2.contourArea(largest) > 500:
                x, y, w, h = cv2.boundingRect(largest)
                img_h, img_w = image.shape[:2]
                self.error_x = (x + w / 2) - (img_w / 2)
                self.error_y = (y + h / 2) - (img_h / 2)
                self.target_detected = True
                self.target_mask = np.zeros((img_h, img_w), dtype=np.uint8)
                cv2.drawContours(self.target_mask, [largest], -1, 255, -1)
                self._update_target_depth()
                return
        self.target_detected = False

    def _update_target_depth(self):
        if self.depth_img is None or self.target_mask is None: return
        dh, dw = self.depth_img.shape
        mask_resized = cv2.resize(self.target_mask, (dw, dh), interpolation=cv2.INTER_NEAREST)
        target_pixels = self.depth_img[mask_resized > 0]
        if len(target_pixels) > 0:
            valid = target_pixels[(target_pixels > 0) & (target_pixels < 5000)]
            if len(valid) > 0:
                self.target_depth_mm = int(np.mean(valid))

    def robot_state_callback(self, msg):
        self.current_robot_state = json.loads(msg.data)

    def grasp_state_callback(self, msg):
        data = json.loads(msg.data)
        self.is_grasping = data.get('is_grasping', False)
        self.object_in_zone = data.get('object_detected', False)

    def main_loop(self):
        if self.state == State.CALIBRATE: self.handle_calibrate()
        elif self.state == State.READY: self.handle_ready()
        elif self.state == State.ALIGN: self.handle_align()
        elif self.state == State.APPROACH: self.handle_approach()
        elif self.state == State.PRE_GRASP: self.handle_pre_grasp()
        elif self.state == State.GRASP: self.handle_grasp()
        elif self.state == State.LIFT: self.handle_lift()
        elif self.state == State.PLACE: self.handle_place()
        elif self.state == State.DROP: self.handle_drop()
        elif self.state == State.RETURN: self.handle_return()
        self.publish_command()

    def handle_calibrate(self):
        self.current_cmd = dict(self.VIEW_POSE)
        elapsed = time.time() - self.state_enter_time
        if 0.5 < elapsed < 2.5:
            if self.target_detected and self.target_depth_mm < 5000:
                self.calib_target_depths.append(self.target_depth_mm)
        elif elapsed >= 2.5:
            if len(self.calib_target_depths) < 3:
                self.calib_target_depths.clear()
                self.state_enter_time = time.time()
                return
            target_depth = int(np.median(self.calib_target_depths))
            self.PRE_GRASP_DEPTH = int(target_depth * 0.45)
            self.GRASP_DEPTH     = int(target_depth * 0.25)
            self.transition_to(State.READY)

    def handle_ready(self):
        self.current_cmd = dict(self.VIEW_POSE)
        if time.time() - self.state_enter_time > 2.0 and self.target_detected:
            self.prev_target_depth = self.target_depth_mm
            self.depth_stall_count = 0
            self.transition_to(State.ALIGN)

    def handle_align(self):
        if not self.target_detected: return
        if abs(self.error_x) > self.ALIGN_TOLERANCE_X:
            correction = -self.error_x * self.A1_GAIN
            self.current_cmd['a1'] += correction
            self.current_cmd['a1'] = max(-90.0, min(90.0, self.current_cmd['a1']))
        if abs(self.error_x) < self.ALIGN_TOLERANCE_X:
            self.transition_to(State.APPROACH)

    def handle_approach(self):
        depth = self.target_depth_mm
        if not self.target_detected:
            self.transition_to(State.READY)
            return

        self.current_cmd['grip'] = self.OPEN_GRIP 
        if abs(self.error_x) > self.ALIGN_TOLERANCE_X:
            self.current_cmd['a1'] += -self.error_x * self.A1_GAIN * 0.5

        speed = self.get_descent_speed()
        if speed > 0:
            if depth >= self.prev_target_depth - 5:
                self.depth_stall_count += 1
                if self.depth_stall_count > 20:
                    self.transition_to(State.READY)
                    return
            else: self.depth_stall_count = 0
            self.prev_target_depth = depth

        if depth > self.PRE_GRASP_DEPTH:
            reach_comp = self.error_y * 0.01 * speed 
            self.current_cmd['a2'] = max(self.current_cmd['a2'] + self.A2_BASE_STEP * speed + reach_comp, -70.0)
            self.current_cmd['a3'] = max(self.current_cmd['a3'] + self.A3_BASE_STEP * speed - reach_comp, -50.0)
            self.compensate_camera()
        else:
            self.transition_to(State.PRE_GRASP)

    def handle_pre_grasp(self):
        depth = self.target_depth_mm
        self.current_cmd['grip'] = self.OPEN_GRIP 

        if not self.target_detected:
            self.transition_to(State.READY)
            return

        if self.object_in_zone:
            self.transition_to(State.GRASP)
            return

        if depth > self.GRASP_DEPTH:
            speed = self.get_descent_speed()
            reach_comp = self.error_y * 0.015 * speed
            descent_multiplier = 0.1 if abs(self.error_y) > 30 else 0.3
            self.current_cmd['a2'] = max(self.current_cmd['a2'] + self.A2_BASE_STEP * descent_multiplier * speed + reach_comp, -80.0)
            self.current_cmd['a3'] = max(self.current_cmd['a3'] + self.A3_BASE_STEP * descent_multiplier * speed - reach_comp, -60.0)
            self.compensate_camera()
        else:
            self.transition_to(State.GRASP)

    def handle_grasp(self):
        elapsed = time.time() - self.state_enter_time

        if self.object_in_zone:
            if elapsed < 0.5:
                self.current_cmd['grip'] = self.OPEN_GRIP
            else:
                self.current_cmd['grip'] = self.CLOSE_GRIP
            
            if self.is_grasping and elapsed >= 0.5:
                self.get_logger().info('🎉 파지 성공! 스무스하게 올라갑니다~')
                self.transition_to(State.LIFT)
            elif elapsed > 8.0:
                self.current_cmd['grip'] = self.OPEN_GRIP
                self.transition_to(State.READY)
        else:
            self.current_cmd['grip'] = self.OPEN_GRIP  
            if self.target_depth_mm < 5:
                self.transition_to(State.READY)
                return

            reach_comp = self.error_y * 0.015 
            self.current_cmd['a2'] = max(self.current_cmd['a2'] + self.A2_GRASP_STEP + reach_comp, -80.0)
            self.current_cmd['a3'] = max(self.current_cmd['a3'] + self.A3_GRASP_STEP - reach_comp, -60.0)
            self.compensate_camera()

    # 💡 [스무스 모드 적용 1] 천천히 들어 올리기
    def handle_lift(self):
        target = dict(self.LIFT_POSE)
        target['grip'] = self.CLOSE_GRIP 
        
        elapsed = time.time() - self.state_enter_time
        if not self.is_grasping and elapsed > 1.0:
            self.get_logger().warn('⚠️ 올리다가 놓침!')
            self.transition_to(State.READY)
            return

        # 초당 25도(틱당 5도)의 속도로 부드럽게 올라감
        is_arrived = self.smooth_move(target, max_step=5.0) 
        if is_arrived and elapsed > 1.0:
            self.transition_to(State.PLACE)

    # 💡 [스무스 모드 적용 2] 휙 돌지 않고 부드럽게 배달 장소로 가기
    def handle_place(self):
        target = dict(self.PLACE_POSE)
        target['grip'] = self.CLOSE_GRIP
        
        # 초당 20도(틱당 4도)의 속도로 안전하게 배송
        is_arrived = self.smooth_move(target, max_step=4.0)
        
        if is_arrived:
            self.transition_to(State.DROP)

    def handle_drop(self):
        # 자리에 도착하면 그립만 열기
        self.current_cmd['grip'] = self.OPEN_GRIP
        
        elapsed = time.time() - self.state_enter_time
        if elapsed > 1.5:
            self.get_logger().info('📦 툭! 큐브 배달 완료!')
            self.transition_to(State.RETURN)
    
    # 💡 [스무스 모드 적용 3] 부드럽게 초기 자세로 복귀
    def handle_return(self):
        target = dict(self.VIEW_POSE)
        target['grip'] = self.OPEN_GRIP
        
        # 돌아올 때는 초당 30도(틱당 6도)로 약간 경쾌하게 복귀
        is_arrived = self.smooth_move(target, max_step=6.0)
        
        if is_arrived:
            self.get_logger().info('🔁 대기 상태로 복귀 완료! 다음 작업을 찾습니다.')
            self.transition_to(State.READY)

    def transition_to(self, new_state):
        old = self.state
        self.state = new_state
        self.state_enter_time = time.time()
        self.get_logger().info(f'🔄 {old.value} → {new_state.value}')

    def publish_command(self):
        msg = String()
        msg.data = json.dumps(self.current_cmd)
        self.cmd_pub.publish(msg)

def main(args=None):
    rclpy.init(args=args)
    node = PickAndPlaceNode()
    try: rclpy.spin(node)
    except KeyboardInterrupt: pass
    finally:
        node.destroy_node()
        rclpy.shutdown()

if __name__ == '__main__':
    main()