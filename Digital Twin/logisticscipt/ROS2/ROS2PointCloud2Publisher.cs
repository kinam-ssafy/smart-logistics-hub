using UnityEngine;
using System;
using Unity.Robotics.ROSTCPConnector;
using RosMessageTypes.Sensor;
using RosMessageTypes.Std;
using RosMessageTypes.BuiltinInterfaces;

namespace GiraffeBot.ROS2
{
    /// <summary>
    /// Publishes 3D LiDAR data as sensor_msgs/PointCloud2 to ROS2.
    /// Attach to: same GameObject as Lidar3D_OusterOS1 (lidar3d_rr, lidar3d_fl)
    /// </summary>
    public class ROS2PointCloud2Publisher : MonoBehaviour
    {
        [Header("ROS2 Configuration")]
        public string robotNamespace = "robot_01";
        public string sensorName = "lidar3d_fl";
        public float publishRateHz = 10f;
        public bool enablePublishing = true;

        private Sensors.Lidar3D_OusterOS1 lidarSensor;
        private ROSConnection ros;
        private float lastPublishTime;
        private float publishPeriod;
        private uint sequenceNumber = 0;
        private string resolvedTopic;
        private string resolvedFrameId;

        private void Start()
        {
            lidarSensor = GetComponent<Sensors.Lidar3D_OusterOS1>();
            if (lidarSensor == null)
            {
                Debug.LogError($"[ROS2PointCloud2Publisher] No Lidar3D_OusterOS1 found on {gameObject.name}!");
                enabled = false;
                return;
            }

            resolvedTopic = $"/{robotNamespace}/{sensorName}/points";
            resolvedFrameId = $"{robotNamespace}/{sensorName}_link";

            publishPeriod = publishRateHz > 0 ? 1f / publishRateHz : 0f;
            lidarSensor.OnScanComplete += OnScanData;

            ros = ROSConnection.GetOrCreateInstance();
            ros.RegisterPublisher<PointCloud2Msg>(resolvedTopic);

            Debug.Log($"[{robotNamespace}] PointCloud2 Publisher: {resolvedTopic} (frame: {resolvedFrameId})");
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
            PublishPointCloud2(scanData);
        }

        private void PublishPointCloud2(Sensors.LidarScanData scanData)
        {
            if (scanData.points == null || scanData.points.Length == 0) return;

            var msg = new PointCloud2Msg();

            // Header
            msg.header = new HeaderMsg();
            msg.header.stamp = GetROSTimestamp(scanData.timestamp);
            msg.header.frame_id = resolvedFrameId;

            // Point cloud structure
            int numPoints = scanData.points.Length;
            int pointStep = 16; // x(4) + y(4) + z(4) + intensity(4)

            msg.height = 1;
            msg.width = (uint)numPoints;
            msg.is_bigendian = false;
            msg.point_step = (uint)pointStep;
            msg.row_step = (uint)(numPoints * pointStep);
            msg.is_dense = true;

            // Define fields
            msg.fields = new PointFieldMsg[4];
            msg.fields[0] = CreatePointField("x", 0, PointFieldMsg.FLOAT32, 1);
            msg.fields[1] = CreatePointField("y", 4, PointFieldMsg.FLOAT32, 1);
            msg.fields[2] = CreatePointField("z", 8, PointFieldMsg.FLOAT32, 1);
            msg.fields[3] = CreatePointField("intensity", 12, PointFieldMsg.FLOAT32, 1);

            // Pack point data
            byte[] data = new byte[numPoints * pointStep];
            for (int i = 0; i < numPoints; i++)
            {
                int offset = i * pointStep;
                Buffer.BlockCopy(BitConverter.GetBytes(scanData.points[i].x), 0, data, offset, 4);
                Buffer.BlockCopy(BitConverter.GetBytes(scanData.points[i].y), 0, data, offset + 4, 4);
                Buffer.BlockCopy(BitConverter.GetBytes(scanData.points[i].z), 0, data, offset + 8, 4);
                Buffer.BlockCopy(BitConverter.GetBytes(scanData.intensities[i]), 0, data, offset + 12, 4);
            }
            msg.data = data;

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

        private PointFieldMsg CreatePointField(string name, uint offset, byte datatype, uint count)
        {
            var field = new PointFieldMsg();
            field.name = name;
            field.offset = offset;
            field.datatype = datatype;
            field.count = count;
            return field;
        }
    }
}
