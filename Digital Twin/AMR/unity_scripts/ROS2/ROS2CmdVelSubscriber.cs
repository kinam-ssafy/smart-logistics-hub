using UnityEngine;
using Unity.Robotics.ROSTCPConnector;
using RosMessageTypes.Geometry;

namespace GiraffeBot.ROS2
{
    /// <summary>
    /// Subscribes to cmd_vel topic and moves the robot via ArticulationBody velocity.
    /// [v3] Physics-based movement — velocity 기반 이동으로 충돌 감지 활성화.
    ///      TeleportRoot에서 velocity 대입으로 변경하여 BoxCollider 충돌 처리.
    ///      angular.z는 무시 (차체 방향 항상 고정).
    /// Auto-attached by GiraffeBotSensorManager.
    /// </summary>
    public class ROS2CmdVelSubscriber : MonoBehaviour
    {
        [Header("ROS2 Configuration")]
        public string robotNamespace = "robot_01";

        [Header("Motion Control")]
        public float maxLinearSpeed = 1.5f;
        public float cmdTimeout = 0.5f;

        private ArticulationBody rootBody;
        private float navLinX, navLinY;
        private float lastCmdTime = -999f;
        private string resolvedTopic;
        private Quaternion fixedRotation;

        private void Start()
        {
            // Find root ArticulationBody
            foreach (var ab in GetComponentsInChildren<ArticulationBody>())
            {
                if (ab.isRoot) { rootBody = ab; break; }
            }

            if (rootBody == null)
            {
                Debug.LogError($"[{robotNamespace}] CmdVelSubscriber: No root ArticulationBody found!");
                enabled = false;
                return;
            }

            // 초기 방향을 고정값으로 저장
            fixedRotation = rootBody.transform.rotation;

            resolvedTopic = $"/{robotNamespace}/cmd_vel";
            var ros = ROSConnection.GetOrCreateInstance();
            ros.Subscribe<TwistMsg>(resolvedTopic, OnCmdVelReceived);

            Debug.Log($"[{robotNamespace}] CmdVel Subscriber: {resolvedTopic} (Omni, no rotation)");
        }

        private void OnCmdVelReceived(TwistMsg msg)
        {
            navLinX = Mathf.Clamp((float)msg.linear.x, -maxLinearSpeed, maxLinearSpeed);
            navLinY = Mathf.Clamp((float)msg.linear.y, -maxLinearSpeed, maxLinearSpeed);
            // angular.z 무시 — 차체 회전 없음
            lastCmdTime = Time.time;
        }

        private void FixedUpdate()
        {
            if (rootBody == null) return;

            // Timeout — stop if no cmd_vel received
            if (Time.time - lastCmdTime > cmdTimeout)
            {
                navLinX = navLinY = 0f;
                rootBody.velocity = Vector3.zero;
                rootBody.angularVelocity = Vector3.zero;
                return;
            }

            if (Mathf.Abs(navLinX) < 0.001f &&
                Mathf.Abs(navLinY) < 0.001f)
            {
                rootBody.velocity = Vector3.zero;
                rootBody.angularVelocity = Vector3.zero;
                return;
            }

            // ROS cmd_vel은 로봇 로컬 프레임 기준이지만,
            // 차체가 회전하지 않으므로 고정 방향 기준으로 변환
            // ROS X(forward) -> Unity Z, ROS Y(left) -> Unity -X
            Vector3 localVel = new Vector3(-navLinY, 0f, navLinX);
            Vector3 worldVel = fixedRotation * localVel;

            // 물리 기반 이동 — 충돌 감지 활성화
            rootBody.velocity = worldVel;
            rootBody.angularVelocity = Vector3.zero;  // 회전 고정
        }
    }
}
