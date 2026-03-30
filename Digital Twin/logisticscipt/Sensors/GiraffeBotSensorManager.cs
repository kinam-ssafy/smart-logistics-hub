using UnityEngine;
using System.Collections.Generic;
using Unity.Robotics.ROSTCPConnector;
using RosMessageTypes.Std;

namespace GiraffeBot.Sensors
{
    /// <summary>
    /// Central manager for all LiDAR sensors on the giraffe_bot.
    /// 
    /// [v6] SLAM 최적화 버전
    ///   - 기본 모드: 전방 2D LiDAR 1개만 활성화 (SLAM 매핑용)
    ///   - OperationMode로 단계별 센서 활성화 지원
    ///   - 3D LiDAR, 후방 2D LiDAR는 Setup은 하되 기본 비활성
    ///   - 추후 Nav2 확장 시 Navigation 모드로 전환하면 추가 센서 활성화
    ///   - Collider 필터링 방식 유지 (레이어 불필요)
    /// </summary>
    public class GiraffeBotSensorManager : MonoBehaviour
    {
        /// <summary>
        /// 운용 모드에 따라 활성화할 센서 조합을 결정합니다.
        ///   SlamMapping:  전방 2D LiDAR 1개만 (slam_toolbox용)
        ///   Navigation:   2D 2개 + 3D 1개 (Nav2 costmap 확장 시)
        ///   FullSensing:  모든 센서 활성화
        /// </summary>
        public enum OperationMode
        {
            SlamMapping,
            Navigation,
            FullSensing
        }

        [Header("Robot Configuration")]
        [Tooltip("로봇 네임스페이스. 멀티 로봇 시 각각 다르게 설정 (예: robot_01, robot_02)")]
        public string robotNamespace = "robot_01";

        [Tooltip("시작 시 운용 모드. SLAM 매핑 중에는 SlamMapping 권장")]
        public OperationMode startMode = OperationMode.SlamMapping;

        [Header("ROS-TCP-Connector Settings")]
        public string rosIPAddress = "172.21.246.226";
        public int rosPort = 10000;

        [Header("Sensor References (auto-detected if empty)")]
        public Transform lidar3d_rr_transform;
        public Transform lidar3d_fl_transform;
        public Transform lidar2d_f_transform;
        public Transform lidar2d_r_transform;

        [Header("Front Camera (Tote Alignment)")]
        public Transform front_camera_transform;

        [Header("3D LiDAR Vertical FOV")]
        [Tooltip("수직 FOV 최소 각도 (0 = 수평, 양수 = 위쪽만 스캔)")]
        public float lidar3d_verticalAngleMin = 0f;
        [Tooltip("수직 FOV 최대 각도")]
        public float lidar3d_verticalAngleMax = 45f;

        private Dictionary<string, LidarSensorBase> sensors = new Dictionary<string, LidarSensorBase>();
        private Camera frontCamera;
        private ROS2.ROS2CameraPublisher frontCamPublisher;
        private HashSet<Collider> selfColliders = new HashSet<Collider>();
        private OperationMode currentMode;

        private void Start()
        {
            ConfigureROS2();
            CollectSelfColliders();
            FindSensorMountPoints();
            SetupSensors();

            // 시작 모드 적용
            SetOperationMode(startMode);

            Debug.Log($"=== [{robotNamespace}] Sensor Manager v6 (Optimized) ===");
            Debug.Log($"  Operation mode: {currentMode}");
            Debug.Log($"  Registered sensors: {sensors.Count}");
            Debug.Log($"  Self colliders: {selfColliders.Count} (ignored by LiDAR)");
            Debug.Log($"  ROS endpoint: {rosIPAddress}:{rosPort}");
            Debug.Log($"=========================================================");
        }

        private void ConfigureROS2()
        {
            ROSConnection.GetOrCreateInstance().RosIPAddress = rosIPAddress;
            ROSConnection.GetOrCreateInstance().RosPort = rosPort;
        }

        /// <summary>
        /// 이 로봇의 모든 자식 오브젝트에서 Collider를 수집합니다.
        /// LiDAR 센서에 전달하여 self-hit을 방지합니다.
        /// </summary>
        private void CollectSelfColliders()
        {
            selfColliders.Clear();
            Collider[] colliders = GetComponentsInChildren<Collider>(true);
            foreach (var col in colliders)
            {
                selfColliders.Add(col);
            }
            Debug.Log($"  [{robotNamespace}] Collected {selfColliders.Count} self colliders");
        }

        private void FindSensorMountPoints()
        {
            if (lidar3d_rr_transform == null)
                lidar3d_rr_transform = FindDeepChild(transform, "lidar3d_rr");
            if (lidar3d_fl_transform == null)
                lidar3d_fl_transform = FindDeepChild(transform, "lidar3d_fl");
            if (lidar2d_f_transform == null)
                lidar2d_f_transform = FindDeepChild(transform, "lidar2d_f");
            if (lidar2d_r_transform == null)
                lidar2d_r_transform = FindDeepChild(transform, "lidar2d_r");
            if (front_camera_transform == null)
                front_camera_transform = FindDeepChild(transform, "front_camera");
        }

        private void SetupSensors()
        {
            string framePrefix = robotNamespace;

            // --- 2D LiDAR (전방) — SLAM 핵심 센서 ---
            if (lidar2d_f_transform != null)
                sensors["lidar2d_f"] = SetupSickTiM781(
                    lidar2d_f_transform.gameObject,
                    "lidar2d_f",
                    $"{framePrefix}/lidar2d_f_link");

            // --- 2D LiDAR (후방) — Nav2 확장용, 기본 비활성 ---
            if (lidar2d_r_transform != null)
                sensors["lidar2d_r"] = SetupSickTiM781(
                    lidar2d_r_transform.gameObject,
                    "lidar2d_r",
                    $"{framePrefix}/lidar2d_r_link");

            // --- 3D LiDAR — Nav2 costmap 확장용, 기본 비활성 ---
            if (lidar3d_rr_transform != null)
                sensors["lidar3d_rr"] = SetupOusterOS1(
                    lidar3d_rr_transform.gameObject,
                    "lidar3d_rr",
                    $"{framePrefix}/lidar3d_rr_link");

            if (lidar3d_fl_transform != null)
                sensors["lidar3d_fl"] = SetupOusterOS1(
                    lidar3d_fl_transform.gameObject,
                    "lidar3d_fl",
                    $"{framePrefix}/lidar3d_fl_link");

            // TF Publisher (base_link → sensor frames)
            var tfPub = gameObject.GetComponent<ROS2.ROS2TFPublisher>();
            if (tfPub == null)
                tfPub = gameObject.AddComponent<ROS2.ROS2TFPublisher>();
            tfPub.robotNamespace = robotNamespace;
            tfPub.parentFrameId = "base_link";
            tfPub.lidar3d_rr = lidar3d_rr_transform;
            tfPub.lidar3d_fl = lidar3d_fl_transform;
            tfPub.lidar2d_f = lidar2d_f_transform;
            tfPub.lidar2d_r = lidar2d_r_transform;

            // Odom Publisher (odom → base_link TF + /odom topic)
            var odomPub = gameObject.GetComponent<ROS2.ROS2OdomPublisher>();
            if (odomPub == null)
                odomPub = gameObject.AddComponent<ROS2.ROS2OdomPublisher>();
            odomPub.robotNamespace = robotNamespace;

            // CmdVel Subscriber (Nav2/FMS → robot movement)
            var cmdVelSub = gameObject.GetComponent<ROS2.ROS2CmdVelSubscriber>();
            if (cmdVelSub == null)
                cmdVelSub = gameObject.AddComponent<ROS2.ROS2CmdVelSubscriber>();
            cmdVelSub.robotNamespace = robotNamespace;

            // Picking 관련 스크립트 네임스페이스 자동 주입
            var jointSub = gameObject.GetComponent<ROS2.ROS2JointStateSubscriber>();
            if (jointSub != null)
                jointSub.topicName = $"/{robotNamespace}/joint_cmds";

            var jointPub = gameObject.GetComponent<ROS2.ROS2JointStatePublisher>();
            if (jointPub != null)
                jointPub.topicName = $"/{robotNamespace}/joint_states";

            var toteGrip = gameObject.GetComponent<ROS2.ROS2ToteGripSubscriber>();
            if (toteGrip != null)
            {
                toteGrip.topicName = $"/{robotNamespace}/tote_grip";
                toteGrip.queryTopicName = $"/{robotNamespace}/tote_objects_query";
                toteGrip.responseTopicName = $"/{robotNamespace}/tote_objects";
            }

            // Front Camera (Tote alignment — default OFF, ROS2 Bool로 ON/OFF 제어)
            if (front_camera_transform != null)
            {
                frontCamera = front_camera_transform.GetComponent<Camera>();
                if (frontCamera == null)
                    frontCamera = front_camera_transform.gameObject.AddComponent<Camera>();

                frontCamPublisher = front_camera_transform.GetComponent<ROS2.ROS2CameraPublisher>();
                if (frontCamPublisher == null)
                    frontCamPublisher = front_camera_transform.gameObject.AddComponent<ROS2.ROS2CameraPublisher>();
                frontCamPublisher.topicName = $"/{robotNamespace}/front_camera/compressed";
                frontCamPublisher.frameId = $"{robotNamespace}/front_camera_link";
                frontCamPublisher.imageWidth = 640;
                frontCamPublisher.imageHeight = 480;
                frontCamPublisher.publishRateHz = 10f;

                // 기본 OFF — ROS2 Bool 메시지 또는 SetFrontCamera(true)로 켜기
                SetFrontCamera(false);

                var ros = ROSConnection.GetOrCreateInstance();
                ros.Subscribe<BoolMsg>(
                    $"/{robotNamespace}/front_camera/enable",
                    OnFrontCameraEnable);

                Debug.Log($"  [{robotNamespace}] Front Camera → /{robotNamespace}/front_camera/compressed (default OFF, ROS2 Bool 제어)");
            }
        }

        private Lidar3D_OusterOS1 SetupOusterOS1(GameObject obj, string sensorName, string frameId)
        {
            var sensor = obj.GetComponent<Lidar3D_OusterOS1>();
            if (sensor == null) sensor = obj.AddComponent<Lidar3D_OusterOS1>();
            sensor.frameId = frameId;
            sensor.SetSelfColliders(selfColliders);
            sensor.verticalAngleMin = lidar3d_verticalAngleMin;
            sensor.verticalAngleMax = lidar3d_verticalAngleMax;
            sensor.verticalFOV = lidar3d_verticalAngleMax - lidar3d_verticalAngleMin;

            var pub = obj.GetComponent<ROS2.ROS2PointCloud2Publisher>();
            if (pub == null) pub = obj.AddComponent<ROS2.ROS2PointCloud2Publisher>();
            pub.robotNamespace = robotNamespace;
            pub.sensorName = sensorName;

            var viz = obj.GetComponent<LidarVisualizer>();
            if (viz == null) viz = obj.AddComponent<LidarVisualizer>();
            viz.showVisualization = false;

            Debug.Log($"  [{robotNamespace}] Ouster OS1-32 '{obj.name}' → /{robotNamespace}/{sensorName}/points");
            return sensor;
        }

        private Lidar2D_SickTiM781 SetupSickTiM781(GameObject obj, string sensorName, string frameId)
        {
            var sensor = obj.GetComponent<Lidar2D_SickTiM781>();
            if (sensor == null) sensor = obj.AddComponent<Lidar2D_SickTiM781>();
            sensor.frameId = frameId;
            sensor.SetSelfColliders(selfColliders);

            var pub = obj.GetComponent<ROS2.ROS2LaserScanPublisher>();
            if (pub == null) pub = obj.AddComponent<ROS2.ROS2LaserScanPublisher>();
            pub.robotNamespace = robotNamespace;
            pub.sensorName = sensorName;

            var viz = obj.GetComponent<LidarVisualizer>();
            if (viz == null) viz = obj.AddComponent<LidarVisualizer>();
            viz.showVisualization = false;

            Debug.Log($"  [{robotNamespace}] SICK TiM781 '{obj.name}' → /{robotNamespace}/{sensorName}/scan");
            return sensor;
        }

        // ===================================================================
        //  운용 모드 전환
        // ===================================================================

        /// <summary>
        /// 운용 모드를 변경하여 필요한 센서만 활성화합니다.
        /// Inspector에서 startMode를 변경하거나, 런타임에서 호출 가능합니다.
        /// 
        /// 예) SLAM 매핑 완료 후 Nav2로 전환:
        ///   FindObjectOfType&lt;GiraffeBotSensorManager&gt;().SetOperationMode(OperationMode.Navigation);
        /// </summary>
        public void SetOperationMode(OperationMode mode)
        {
            currentMode = mode;

            switch (mode)
            {
                case OperationMode.SlamMapping:
                    // 전방 2D LiDAR 1개만 — SLAM에 충분
                    SetSensorEnabled("lidar2d_f", true);
                    SetSensorEnabled("lidar2d_r", false);
                    SetSensorEnabled("lidar3d_rr", false);
                    SetSensorEnabled("lidar3d_fl", false);
                    Debug.Log($"[{robotNamespace}] Mode: SlamMapping — lidar2d_f only");
                    break;

                case OperationMode.Navigation:
                    // 2D 전후방 + 3D 1개 (costmap용)
                    SetSensorEnabled("lidar2d_f", true);
                    SetSensorEnabled("lidar2d_r", true);
                    SetSensorEnabled("lidar3d_rr", true);
                    SetSensorEnabled("lidar3d_fl", false);
                    Debug.Log($"[{robotNamespace}] Mode: Navigation — 2D x2 + 3D x1");
                    break;

                case OperationMode.FullSensing:
                    // 모든 센서 활성화
                    SetAllSensorsEnabled(true);
                    Debug.Log($"[{robotNamespace}] Mode: FullSensing — all sensors active");
                    break;
            }
        }

        public OperationMode GetCurrentMode()
        {
            return currentMode;
        }

        // ===================================================================
        //  센서 개별/전체 제어
        // ===================================================================

        private void SetSensorEnabled(string name, bool enabled)
        {
            LidarSensorBase sensor;
            if (sensors.TryGetValue(name, out sensor))
            {
                sensor.enabled = enabled;

                // ROS Publisher도 함께 비활성화하여 빈 메시지 발행 방지
                var pc2Pub = sensor.GetComponent<ROS2.ROS2PointCloud2Publisher>();
                if (pc2Pub != null) pc2Pub.enabled = enabled;

                var laserPub = sensor.GetComponent<ROS2.ROS2LaserScanPublisher>();
                if (laserPub != null) laserPub.enabled = enabled;

                var viz = sensor.GetComponent<LidarVisualizer>();
                if (viz != null) viz.enabled = enabled;
            }
        }

        public void SetAllSensorsEnabled(bool enabled)
        {
            foreach (var kvp in sensors)
            {
                SetSensorEnabled(kvp.Key, enabled);
            }
        }

        public LidarSensorBase GetSensor(string name)
        {
            LidarSensorBase sensor;
            sensors.TryGetValue(name, out sensor);
            return sensor;
        }

        // ===================================================================
        //  Front Camera ROS2 제어
        // ===================================================================

        private void OnFrontCameraEnable(BoolMsg msg)
        {
            SetFrontCamera(msg.data);
        }

        /// <summary>
        /// Front camera ON/OFF. 유일한 제어 진입점.
        /// ROS2 Bool 메시지, 또는 다른 스크립트에서 호출.
        /// </summary>
        public void SetFrontCamera(bool on)
        {
            if (frontCamera != null) frontCamera.enabled = on;
            if (frontCamPublisher != null) frontCamPublisher.enablePublishing = on;
            Debug.Log($"[{robotNamespace}] Front Camera → {(on ? "ON" : "OFF")}");
        }

        private Transform FindDeepChild(Transform parent, string name)
        {
            foreach (Transform child in parent)
            {
                if (child.name == name) return child;
                Transform result = FindDeepChild(child, name);
                if (result != null) return result;
            }
            return null;
        }
    }
}
