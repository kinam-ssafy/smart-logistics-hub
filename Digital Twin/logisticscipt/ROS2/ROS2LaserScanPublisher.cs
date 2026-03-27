using UnityEngine;
using Unity.Robotics.ROSTCPConnector;
using RosMessageTypes.Sensor;
using RosMessageTypes.Std;
using RosMessageTypes.BuiltinInterfaces;

namespace GiraffeBot.ROS2
{
    /// <summary>
    /// Publishes 2D LiDAR data as sensor_msgs/LaserScan to ROS2.
    /// Attach to: same GameObject as Lidar2D_SickTiM781 (lidar2d_f, lidar2d_r)
    /// </summary>
    public class ROS2LaserScanPublisher : MonoBehaviour
    {
        [Header("ROS2 Configuration")]
        public string robotNamespace = "robot_01";
        public string sensorName = "lidar2d_f";
        public float publishRateHz = 15f;
        public bool enablePublishing = true;

        private Sensors.Lidar2D_SickTiM781 lidarSensor;
        private ROSConnection ros;
        private float lastPublishTime;
        private float publishPeriod;
        private uint sequenceNumber = 0;
        private string resolvedTopic;
        private string resolvedFrameId;

        private void Start()
        {
            lidarSensor = GetComponent<Sensors.Lidar2D_SickTiM781>();
            if (lidarSensor == null)
            {
                Debug.LogError($"[ROS2LaserScanPublisher] No Lidar2D_SickTiM781 found on {gameObject.name}!");
                enabled = false;
                return;
            }

            resolvedTopic = $"/{robotNamespace}/{sensorName}/scan";
            resolvedFrameId = $"{robotNamespace}/{sensorName}_link";

            publishPeriod = publishRateHz > 0 ? 1f / publishRateHz : 0f;
            lidarSensor.OnScanComplete += OnScanData;

            ros = ROSConnection.GetOrCreateInstance();
            ros.RegisterPublisher<LaserScanMsg>(resolvedTopic);

            Debug.Log($"[{robotNamespace}] LaserScan Publisher: {resolvedTopic} (frame: {resolvedFrameId})");
        }

        private void OnDestroy()
        {
            if (lidarSensor != null)
                lidarSensor.OnScanComplete -= OnScanData;
        }

        private void OnScanData(Sensors.LidarScanData scanData)
        {
            if (!enablePublishing) return;
            if (publishPeriod > 0 && Time.time - lastPublishTime < publishPeriod)
                return;
            lastPublishTime = Time.time;
            PublishLaserScan(scanData);
        }

        private void PublishLaserScan(Sensors.LidarScanData scanData)
        {
            if (scanData.ranges == null || scanData.ranges.Length == 0) return;

            var msg = new LaserScanMsg();

            // Header
            msg.header = new HeaderMsg();
            msg.header.stamp = GetROSTimestamp(scanData.timestamp);
            msg.header.frame_id = resolvedFrameId;

            // LaserScan fields
            msg.angle_min = scanData.angleMin;
            msg.angle_max = scanData.angleMax;
            msg.angle_increment = scanData.angleIncrement;
            msg.time_increment = scanData.timeIncrement;
            msg.scan_time = scanData.scanTime;
            msg.range_min = scanData.rangeMin;
            msg.range_max = scanData.rangeMax;

            // Range and intensity data
            msg.ranges = scanData.ranges;
            msg.intensities = scanData.intensities;

            ros.Publish(resolvedTopic, msg);
            sequenceNumber++;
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
