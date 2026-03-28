using UnityEngine;

namespace RobotFMS.Zone
{
    /// <summary>
    /// 로봇 루트 GameObject에 부착.
    /// 활성화 시 RobotRegistry에 자동 등록, 비활성화 시 해제.
    /// GiraffeBotSensorManager의 robotNamespace와 동일한 값을 사용하세요.
    /// </summary>
    public class RobotIdentifier : MonoBehaviour
    {
        [Tooltip("ROS2 robotNamespace와 동일하게 (예: robot_01)")]
        public string robotId = "robot_01";

        void OnEnable()  => RobotRegistry.Register(this);
        void OnDisable() => RobotRegistry.Unregister(this);
    }
}
