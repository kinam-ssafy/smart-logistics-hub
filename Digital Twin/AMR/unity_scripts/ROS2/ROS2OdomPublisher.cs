using UnityEngine;
using Unity.Robotics.ROSTCPConnector;
using RosMessageTypes.Nav;
using RosMessageTypes.Geometry;
using RosMessageTypes.Std;
using RosMessageTypes.Tf2;
using RosMessageTypes.BuiltinInterfaces;

namespace GiraffeBot.ROS2
{
    /// <summary>
    /// Publishes nav_msgs/Odometry and odom → base_link TF from Unity robot position.
    /// Works with both keyboard control (RobotController) and ROS2 cmd_vel control.
    ///
    /// [v2] 수정 사항:
    ///   - wall clock 타임스탬프 사용 (LaserScan/TF Publisher와 동기화)
    ///   - 로봇 정지 시에도 항상 발행 (TF 체인 끊김 방지)
    ///   - velocity 계산 시 dt=0 방어 강화
    /// [v3] SLAM 맵 절대 좌표 모드:
    ///   - AMCL 없이 Unity 월드 좌표에서 직접 맵 좌표 계산
    ///   - 변환 공식: ros_x = unity_z + 65.32, ros_y = -(unity_x + 148.77)
    ///
    /// Attach to: robot root GameObject (same as GiraffeBotSensorManager)
    /// </summary>
    public class ROS2OdomPublisher : MonoBehaviour
    {
        [Header("ROS2 Configuration")]
        public string robotNamespace = "robot_01";
        public string odomTopicName = "/odom";
        public string odomFrameId = "odom";
        public string baseFrameId = "base_link";
        public float publishRateHz = 30f;

        private ROSConnection ros;
        private float publishPeriod;
        private float lastPublishTime;

        // Track position/rotation for velocity calculation
        private Vector3 lastPosition;
        private Quaternion lastRotation;
        private float lastVelTime;

        // Computed velocities
        private float linearVelX;
        private float linearVelY;
        private float angularVelZ;

        // SLAM 맵 변환 오프셋 (initial_pose_setter.py와 동일)
        // ros_x = unity_z + MAP_OFFSET_Z, ros_y = -(unity_x + MAP_OFFSET_X)
        private const float MAP_OFFSET_Z = 65.32f;
        private const float MAP_OFFSET_X = 148.77f;

        // Initial pose (odom origin)
        private Vector3 startPosition;
        private Quaternion startRotation;
        private bool initialized;

        private string resolvedOdomTopic;
        private string resolvedOdomFrameId;
        private string resolvedBaseFrameId;

        private void Start()
        {
            publishPeriod = 1f / publishRateHz;

            // Resolve namespaced topic and frame names
            resolvedOdomTopic = $"/{robotNamespace}/odom";
            resolvedOdomFrameId = $"{robotNamespace}/{odomFrameId}";
            resolvedBaseFrameId = $"{robotNamespace}/{baseFrameId}";

            ros = ROSConnection.GetOrCreateInstance();
            ros.RegisterPublisher<OdometryMsg>(resolvedOdomTopic);
            ros.RegisterPublisher<TFMessageMsg>("/tf");

            // Record starting pose as odom origin
            startPosition = transform.position;
            startRotation = transform.rotation;
            lastPosition = transform.position;
            lastRotation = transform.rotation;
            lastVelTime = Time.time;
            initialized = true;

            Debug.Log($"[{robotNamespace}] Odom Publisher v2 started");
            Debug.Log($"  Topic: {resolvedOdomTopic}");
            Debug.Log($"  TF: {resolvedOdomFrameId} -> {resolvedBaseFrameId}");
            Debug.Log($"  Timestamp: wall clock (synced with LaserScan/TF)");
        }

        private void FixedUpdate()
        {
            if (!initialized) return;
            if (Time.time - lastPublishTime < publishPeriod) return;

            // --- Compute pose in SLAM map frame (absolute coordinates) ---
            // AMCL 없이 Unity 월드 좌표에서 직접 맵 좌표 계산
            Quaternion relRotation = Quaternion.Inverse(startRotation) * transform.rotation;

            // Unity → ROS(SLAM map) coordinate conversion
            float rosX = transform.position.z + MAP_OFFSET_Z;      // unity_z + offset
            float rosY = -(transform.position.x + MAP_OFFSET_X);   // -(unity_x + offset)
            float rosZ = 0f;  // 2D 평면 이동

            // Quaternion: Unity(x,y,z,w) → ROS(-z,x,-y,w)
            Quaternion rosQuat = new Quaternion(
                -relRotation.z, relRotation.x, -relRotation.y, relRotation.w);

            // --- Compute velocities ---
            float dt = Time.time - lastVelTime;
            if (dt > 0.001f)  // dt가 너무 작으면 속도 계산 스킵 (0으로 유지)
            {
                Vector3 posDelta = transform.position - lastPosition;
                Vector3 localDelta = transform.InverseTransformDirection(posDelta);

                linearVelX = localDelta.z / dt;   // forward
                linearVelY = -localDelta.x / dt;  // left

                // Angular velocity around Y (up) axis
                float angleDelta = Quaternion.Angle(lastRotation, transform.rotation);
                Vector3 cross = Vector3.Cross(
                    lastRotation * Vector3.forward,
                    transform.rotation * Vector3.forward);
                float sign = (cross.y >= 0) ? 1f : -1f;
                angularVelZ = sign * angleDelta * Mathf.Deg2Rad / dt;

                lastPosition = transform.position;
                lastRotation = transform.rotation;
                lastVelTime = Time.time;
            }

            lastPublishTime = Time.time;

            // --- Wall clock timestamp (LaserScan/TF와 동일한 방식) ---
            var stamp = GetROSTimestamp();

            // --- Publish Odometry message ---
            var odomMsg = new OdometryMsg();
            odomMsg.header = new HeaderMsg();
            odomMsg.header.stamp = stamp;
            odomMsg.header.frame_id = resolvedOdomFrameId;
            odomMsg.child_frame_id = resolvedBaseFrameId;

            // Pose
            odomMsg.pose = new PoseWithCovarianceMsg();
            odomMsg.pose.pose = new PoseMsg();
            odomMsg.pose.pose.position = new PointMsg(rosX, rosY, rosZ);
            odomMsg.pose.pose.orientation = new QuaternionMsg(
                rosQuat.x, rosQuat.y, rosQuat.z, rosQuat.w);

            // Twist (velocities in child frame)
            odomMsg.twist = new TwistWithCovarianceMsg();
            odomMsg.twist.twist = new TwistMsg();
            odomMsg.twist.twist.linear = new Vector3Msg(linearVelX, linearVelY, 0);
            odomMsg.twist.twist.angular = new Vector3Msg(0, 0, angularVelZ);

            ros.Publish(resolvedOdomTopic, odomMsg);

            // --- Publish odom → base_link TF (항상 발행) ---
            var tfStamped = new TransformStampedMsg();
            tfStamped.header = new HeaderMsg();
            tfStamped.header.stamp = stamp;
            tfStamped.header.frame_id = resolvedOdomFrameId;
            tfStamped.child_frame_id = resolvedBaseFrameId;
            tfStamped.transform = new TransformMsg();
            tfStamped.transform.translation = new Vector3Msg(rosX, rosY, rosZ);
            tfStamped.transform.rotation = new QuaternionMsg(
                rosQuat.x, rosQuat.y, rosQuat.z, rosQuat.w);

            var tfMsg = new TFMessageMsg();
            tfMsg.transforms = new TransformStampedMsg[] { tfStamped };
            ros.Publish("/tf", tfMsg);
        }

        /// <summary>
        /// 시스템 wall clock 사용 (Unix epoch 기준).
        /// LaserScanPublisher, TFPublisher와 동일한 방식으로
        /// ROS2 쪽 타임스탬프 동기화 보장.
        /// </summary>
        private TimeMsg GetROSTimestamp()
        {
            double wallTime = System.DateTimeOffset.UtcNow.ToUnixTimeMilliseconds() / 1000.0;
            int sec = (int)wallTime;
            uint nsec = (uint)((wallTime - sec) * 1e9);
            return new TimeMsg(sec, nsec);
        }
    }
}