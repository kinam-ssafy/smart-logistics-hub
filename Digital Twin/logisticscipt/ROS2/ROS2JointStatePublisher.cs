using UnityEngine;
using Unity.Robotics.ROSTCPConnector;
using RosMessageTypes.Sensor;
using RosMessageTypes.Std;

namespace GiraffeBot.ROS2
{
    /// <summary>
    /// Publishes current ArticulationBody joint positions as sensor_msgs/JointState.
    /// Revolute joints: degree -> radian conversion applied.
    /// Prismatic joints: meter value used directly.
    /// Attach to same GameObject as ROS2JointStateSubscriber, reuse its jointMappings.
    /// </summary>
    public class ROS2JointStatePublisher : MonoBehaviour
    {
        [Header("ROS2 Configuration")]
        public string topicName = "/robot_01/joint_states";

        [Header("Publish Rate")]
        [Tooltip("Publishing frequency in Hz")]
        public float publishHz = 10f;

        [Header("Joint Source")]
        [Tooltip("ROS2JointStateSubscriber to reuse joint mappings from")]
        public ROS2JointStateSubscriber jointSubscriber;

        ROSConnection ros;
        float publishInterval;
        float lastPublishTime;
        JointStateMsg msg;

        void Start()
        {
            if (jointSubscriber == null)
                jointSubscriber = GetComponent<ROS2JointStateSubscriber>();

            if (jointSubscriber == null)
            {
                Debug.LogError("[JointStatePub] No ROS2JointStateSubscriber found!");
                enabled = false;
                return;
            }

            ros = ROSConnection.GetOrCreateInstance();
            ros.RegisterPublisher<JointStateMsg>(topicName);

            publishInterval = 1f / publishHz;
            lastPublishTime = Time.time;

            // Pre-allocate message
            int count = jointSubscriber.jointMappings.Count;
            msg = new JointStateMsg
            {
                name = new string[count],
                position = new double[count],
                velocity = new double[count],
                effort = new double[count]
            };

            for (int i = 0; i < count; i++)
                msg.name[i] = jointSubscriber.jointMappings[i].rosJointName;

            Debug.Log($"[JointStatePub] Publishing {count} joints to {topicName} at {publishHz}Hz");
        }

        void FixedUpdate()
        {
            if (Time.time - lastPublishTime < publishInterval)
                return;

            lastPublishTime = Time.time;

            // Update header timestamp
            var now = System.DateTimeOffset.UtcNow;
            long nanoSec = now.ToUnixTimeMilliseconds() * 1000000L;
            msg.header = new HeaderMsg
            {
                stamp = new RosMessageTypes.BuiltinInterfaces.TimeMsg
                {
                    sec = (int)(nanoSec / 1000000000L),
                    nanosec = (uint)(nanoSec % 1000000000L)
                },
                frame_id = "base_link"
            };

            // Read current joint positions
            var mappings = jointSubscriber.jointMappings;
            for (int i = 0; i < mappings.Count; i++)
            {
                var ab = mappings[i].articulationBody;
                if (ab == null || ab.dofCount == 0)
                {
                    msg.position[i] = 0;
                    continue;
                }

                // jointPosition[0]: prismatic=meter, revolute=radian
                msg.position[i] = ab.jointPosition[0];
            }

            ros.Publish(topicName, msg);

            if (publishCount < 3)
            {
                publishCount++;
                Debug.Log($"[JointStatePub] Published #{publishCount} ({mappings.Count} joints)");
            }
        }

        int publishCount = 0;
    }
}
