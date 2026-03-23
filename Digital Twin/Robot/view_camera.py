import rclpy
from rclpy.node import Node
from sensor_msgs.msg import CompressedImage, Image 
import cv2
import numpy as np

class CameraSubscriber(Node):
    def __init__(self):
        super().__init__('camera_subscriber')
        
        # 1. CCTV 컬러 영상 
        self.sub_cctv_color = self.create_subscription(
            CompressedImage, 'robot_camera/compressed', self.cctv_color_callback, 10)
            
        # 2. 손목 컬러 영상 (여기에 AI가 묻을 예정)
        self.sub_gripper_color = self.create_subscription(
            CompressedImage, 'gripper_camera/compressed', self.gripper_color_callback, 10)

        # 3. 손목 3D Depth 영상 
        self.sub_gripper_depth = self.create_subscription(
            Image, 'gripper_camera/depth', self.gripper_depth_callback, 10)
            
        self.get_logger().info('👁️ AI 비전 가동! 빨간 큐브 추적을 시작합니다...')

    def cctv_color_callback(self, msg):
        np_arr = np.frombuffer(msg.data, np.uint8)
        image = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
        cv2.imshow("1. Unity CCTV", image)
        cv2.waitKey(1)

    def gripper_color_callback(self, msg):
        # 영상 디코딩
        np_arr = np.frombuffer(msg.data, np.uint8)
        image = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
        
        # --- [🚀 AI 비전 핵심 로직 시작] ---
        # 1. 색상 인식을 위해 BGR을 HSV(색상, 채도, 명도)로 변환
        hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
        
        # 2. '빨간색'의 범위를 지정 (OpenCV에서 빨강은 0과 180 양끝에 걸쳐있음)
        lower_red1 = np.array([0, 120, 70])
        upper_red1 = np.array([10, 255, 255])
        lower_red2 = np.array([170, 120, 70])
        upper_red2 = np.array([180, 255, 255])
        
        # 3. 마스크(Mask) 생성: 빨간색인 부분만 하얗게, 나머지는 까맣게 만듦
        mask1 = cv2.inRange(hsv, lower_red1, upper_red1)
        mask2 = cv2.inRange(hsv, lower_red2, upper_red2)
        mask = mask1 + mask2
        
        # 4. 하얀색 덩어리(윤곽선, Contours) 찾기
        contours, _ = cv2.findContours(mask, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)
        
        if contours:
            # 가장 큰 덩어리(메인 큐브) 찾기
            largest_contour = max(contours, key=cv2.contourArea)
            area = cv2.contourArea(largest_contour)
            
            # 노이즈(작은 점) 무시: 면적이 500 이상일 때만 타겟으로 인정
            if area > 500: 
                # 5. 물체를 꽉 차게 감싸는 네모 박스(Bounding Box) 추출
                x, y, w, h = cv2.boundingRect(largest_contour)
                
                # 카메라 화면의 중심점과 물체의 중심점 계산
                img_h, img_w = image.shape[:2]
                center_x = int(x + w/2)
                center_y = int(y + h/2)
                
                # 6. 타겟에 초록색 네모 박스와 빨간색 중심점 그리기
                cv2.rectangle(image, (x, y), (x+w, y+h), (0, 255, 0), 2)
                cv2.circle(image, (center_x, center_y), 5, (0, 0, 255), -1)
                
                # 7. 💡 가장 중요한 데이터! 화면 중앙 기준 오차(Error) 계산
                # 이 값이 (0, 0)에 가까워지도록 로봇을 움직이는 것이 '비전 서보잉'
                error_x = center_x - (img_w / 2)
                error_y = center_y - (img_h / 2)
                
                # 영상 좌측 상단에 오차 좌표 글씨 쓰기
                text = f"Target Error: X={error_x}, Y={error_y}"
                cv2.putText(image, text, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
        # --------------------------------------

        cv2.imshow("2. Unity Gripper (AI Vision)", image)
        cv2.waitKey(1)

    def gripper_depth_callback(self, msg):
        # --- 원본 16비트 Depth 데이터 파싱 ---
        depth_arr = np.frombuffer(msg.data, dtype=np.uint16)
        depth_img = depth_arr.reshape((msg.height, msg.width))
        
        # --- 중앙 5x5 영역 평균 거리 (mm) ---
        cy, cx = msg.height // 2, msg.width // 2
        roi = depth_img[max(0,cy-2):cy+3, max(0,cx-2):cx+3]
        center_depth_mm = int(np.mean(roi))
        
        # --- 시각화용 8비트 변환 ---
        depth_display = cv2.normalize(depth_img, None, 0, 255, cv2.NORM_MINMAX, dtype=cv2.CV_8U)
        depth_display = cv2.resize(depth_display, (640, 480), interpolation=cv2.INTER_NEAREST)
        
        # 컬러맵 적용 (흑백보다 직관적: 파랑=가까움, 빨강=멀음)
        depth_color = cv2.applyColorMap(depth_display, cv2.COLORMAP_INFERNO)
        
        # --- 화면에 거리 정보 오버레이 ---
        # 중앙 십자선
        h, w = depth_color.shape[:2]
        cv2.line(depth_color, (w//2 - 20, h//2), (w//2 + 20, h//2), (255, 255, 255), 1)
        cv2.line(depth_color, (w//2, h//2 - 20), (w//2, h//2 + 20), (255, 255, 255), 1)
        
        # 중앙 깊이값 텍스트 (mm → m 환산도 표시)
        depth_m = center_depth_mm / 1000.0
        text = f"Center Depth: {center_depth_mm}mm ({depth_m:.3f}m)"
        cv2.putText(depth_color, text, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
        
        # 최소/최대 거리 정보
        min_d = int(np.min(depth_img[depth_img > 0])) if np.any(depth_img > 0) else 0
        max_d = int(np.max(depth_img))
        info_text = f"Range: {min_d}mm ~ {max_d}mm"
        cv2.putText(depth_color, info_text, (10, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (200, 200, 200), 1)
        
        cv2.imshow("3. Unity Gripper (Depth)", depth_color)
        cv2.waitKey(1)

def main(args=None):
    rclpy.init(args=args)
    node = CameraSubscriber()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        cv2.destroyAllWindows()
        node.destroy_node()
        rclpy.shutdown()

if __name__ == '__main__':
    main()