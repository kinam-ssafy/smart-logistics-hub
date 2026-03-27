using UnityEngine;
using System.Collections.Generic;
using Unity.Robotics.ROSTCPConnector;
using RosMessageTypes.Geometry;
using RosMessageTypes.Std;
using RosMessageTypes.Tf2;
using RosMessageTypes.BuiltinInterfaces;

namespace GiraffeBot.ROS2
{
    /// <summary>
    /// Publishes sensor TF transforms to ROS2.
    /// [v2] 멀티 로봇 지원 - robotNamespace로 TF 토픽과 frame_id 자동 분리
    /// </summary>
    public class ROS2TFPublisher : MonoBehaviour
    {
        [Header("TF Configuration")]
        public string robotNamespace = "robot_01";
        public string parentFrameId = "base_link";
        public float publishRateHz = 50f;

        [Header("Sensor References")]
        public Transform lidar3d_rr;
        public Transform lidar3d_fl;
        public Transform lidar2d_f;
        public Transform lidar2d_r;

        [System.Serializable]
        public class SensorTFConfig
        {
            public Transform sensorTransform;
            public string childFrameId;
        }

        [Header("Additional Sensors (optional)")]
        public List<SensorTFConfig> additionalSensors = new List<SensorTFConfig>();

        private ROSConnection ros;
        private float lastPublishTime;
        private float publishPeriod;
        private string tfTopic;
        private string resolvedParentFrameId;

        private void Start()
        {
            publishPeriod = 1f / publishRateHz;

            // 멀티 로봇: 각 로봇의 TF를 /tf에 발행 (ROS2 표준)
            // frame_id에 네임스페이스를 포함시켜 구분
            tfTopic = "/tf";
            resolvedParentFrameId = $"{robotNamespace}/{parentFrameId}";

            ros = ROSConnection.GetOrCreateInstance();
            ros.RegisterPublisher<TFMessageMsg>(tfTopic);

            Debug.Log($"[{robotNamespace}] TF Publisher -> {tfTopic} (parent: {resolvedParentFrameId})");
        }

        private void FixedUpdate()
        {
            if (Time.time - lastPublishTime < publishPeriod) return;
            lastPublishTime = Time.time;
            PublishTF();
        }

        private void PublishTF()
        {
            List<TransformStampedMsg> transforms = new List<TransformStampedMsg>();
            var stamp = GetROSTimestamp(Time.timeAsDouble);

            string ns = robotNamespace;

            if (lidar3d_rr != null)
                transforms.Add(BuildTFStamped(lidar3d_rr, $"{ns}/lidar3d_rr_link", stamp));
            if (lidar3d_fl != null)
                transforms.Add(BuildTFStamped(lidar3d_fl, $"{ns}/lidar3d_fl_link", stamp));
            if (lidar2d_f != null)
                transforms.Add(BuildTFStamped(lidar2d_f, $"{ns}/lidar2d_f_link", stamp));
            if (lidar2d_r != null)
                transforms.Add(BuildTFStamped(lidar2d_r, $"{ns}/lidar2d_r_link", stamp));

            foreach (var sensor in additionalSensors)
            {
                if (sensor.sensorTransform != null)
                    transforms.Add(BuildTFStamped(
                        sensor.sensorTransform,
                        $"{ns}/{sensor.childFrameId}",
                        stamp));
            }

            if (transforms.Count == 0) return;

            var tfMsg = new TFMessageMsg();
            tfMsg.transforms = transforms.ToArray();
            ros.Publish(tfTopic, tfMsg);
        }

        private TransformStampedMsg BuildTFStamped(Transform sensor, string childFrameId, TimeMsg stamp)
        {
            Vector3 relPos = transform.InverseTransformPoint(sensor.position);
            Quaternion relRot = Quaternion.Inverse(transform.rotation) * sensor.rotation;

            // Unity -> ROS coordinate conversion
            var translation = new Vector3Msg(relPos.z, -relPos.x, relPos.y);
            var rotation = new QuaternionMsg(-relRot.z, relRot.x, -relRot.y, relRot.w);

            var msg = new TransformStampedMsg();
            msg.header = new HeaderMsg();
            msg.header.stamp = stamp;
            msg.header.frame_id = resolvedParentFrameId;
            msg.child_frame_id = childFrameId;
            msg.transform = new TransformMsg();
            msg.transform.translation = translation;
            msg.transform.rotation = rotation;

            return msg;
        }

        private TimeMsg GetROSTimestamp(double unityTime)
        {
            // 시스템 wall clock 사용 (Unix epoch 기준)
            double wallTime = System.DateTimeOffset.UtcNow.ToUnixTimeMilliseconds() / 1000.0;
            int sec = (int)wallTime;
            uint nsec = (uint)((wallTime - sec) * 1e9);
            return new TimeMsg(sec, (uint)nsec);
        }
    }
}