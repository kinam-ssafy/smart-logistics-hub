using UnityEngine;
using Unity.Robotics.ROSTCPConnector;
using RosMessageTypes.Std;

namespace GiraffeBot.ROS2
{
    /// <summary>
    /// ROS2 Bool 토픽으로 카메라 + ROS2CameraPublisher ON/OFF 제어.
    /// 그리퍼 카메라, 스캐너 카메라 등에 부착하여 사용.
    ///
    /// Python 시퀀서에서:
    ///   ros2 topic pub --once /{ns}/gripper_camera/enable std_msgs/Bool "data: true"
    /// </summary>
    [RequireComponent(typeof(Camera))]
    public class ROS2CameraEnable : MonoBehaviour
    {
        [Header("ROS2 Configuration")]
        [Tooltip("Bool 토픽 이름 (true=ON, false=OFF)")]
        public string enableTopic = "/robot_01/gripper_camera/enable";

        [Tooltip("시작 시 카메라 상태")]
        public bool startEnabled = false;

        Camera cam;
        ROS2CameraPublisher camPublisher;
        ROS2DepthPublisher depthPublisher;

        void Start()
        {
            cam = GetComponent<Camera>();
            camPublisher = GetComponent<ROS2CameraPublisher>();
            depthPublisher = GetComponent<ROS2DepthPublisher>();

            // 기본 상태 적용
            SetEnabled(startEnabled);

            var ros = ROSConnection.GetOrCreateInstance();
            ros.Subscribe<BoolMsg>(enableTopic, OnEnableMsg);

            Debug.Log($"[CameraEnable] {gameObject.name} → {enableTopic} "
                    + $"(RGB={camPublisher != null}, Depth={depthPublisher != null}, start={startEnabled})");
        }

        void OnEnableMsg(BoolMsg msg)
        {
            SetEnabled(msg.data);
        }

        void SetEnabled(bool on)
        {
            if (cam != null) cam.enabled = on;
            if (camPublisher != null) camPublisher.enablePublishing = on;
            if (depthPublisher != null) depthPublisher.enablePublishing = on;
            Debug.Log($"[CameraEnable] {gameObject.name} → {(on ? "ON" : "OFF")}");
        }
    }
}
