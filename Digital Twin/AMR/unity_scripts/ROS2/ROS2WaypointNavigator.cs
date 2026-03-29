using UnityEngine;
using Unity.Robotics.ROSTCPConnector;
using RosMessageTypes.Geometry;

namespace GiraffeBot.ROS2
{
    /// <summary>
    /// Nav2 없이 ROS2 target_pose를 받아 Unity 내에서 직접 이동.
    /// TeleportRoot로 직선 이동 (충돌 감지 없음).
    /// 도착 시 nav_result 토픽으로 실제 도착 위치를 발행.
    /// </summary>
    public class ROS2WaypointNavigator : MonoBehaviour
    {
        [Header("ROS2 Configuration")]
        public string robotNamespace = "robot_01";

        [Header("Motion Control")]
        public float maxSpeed = 1.2f;
        public float acceleration = 2.0f;
        public float decelDistance = 1.5f;
        public float arrivalThreshold = 0.1f;

        [Header("Stuck Detection")]
        public float stuckTimeout = 10.0f;

        // SLAM 맵 변환 오프셋 (OdomPublisher, initial_pose_setter.py와 동일)
        // ros_x = unity_z + MAP_OFFSET_Z, ros_y = -(unity_x + MAP_OFFSET_X)
        // 역변환: unity_x = -ros_y - MAP_OFFSET_X, unity_z = ros_x - MAP_OFFSET_Z
        private const float MAP_OFFSET_Z = 65.32f;
        private const float MAP_OFFSET_X = 148.77f;

        private ArticulationBody rootBody;
        private Quaternion fixedRotation;
        private ROSConnection ros;

        // 목표 상태
        private Vector3 targetUnity;
        private bool hasTarget = false;
        private float currentSpeed = 0f;
        private float stuckTimer = 0f;
        private Vector3 lastPosition;

        private void Start()
        {
            foreach (var ab in GetComponentsInChildren<ArticulationBody>())
            {
                if (ab.isRoot) { rootBody = ab; break; }
            }

            if (rootBody == null)
            {
                Debug.LogError($"[{robotNamespace}] WaypointNavigator: No root ArticulationBody found!");
                enabled = false;
                return;
            }

            fixedRotation = rootBody.transform.rotation;
            lastPosition = rootBody.transform.position;

            ros = ROSConnection.GetOrCreateInstance();

            // target_pose 구독 (ROS 좌표계 x, y)
            string targetTopic = $"/{robotNamespace}/target_pose";
            ros.Subscribe<PointMsg>(targetTopic, OnTargetPoseReceived);

            // nav_result 발행 (도착 시 실제 위치를 ROS 좌표로)
            string resultTopic = $"/{robotNamespace}/nav_result";
            ros.RegisterPublisher<PointMsg>(resultTopic);

            Debug.Log($"[{robotNamespace}] WaypointNavigator: listening on {targetTopic}");
        }

        private void OnTargetPoseReceived(PointMsg msg)
        {
            // ROS(SLAM map) 좌표 → Unity 좌표 변환 (OdomPublisher의 역변환)
            float rosX = (float)msg.x;
            float rosY = (float)msg.y;

            float unityX = -rosY - MAP_OFFSET_X;
            float unityZ = rosX - MAP_OFFSET_Z;
            targetUnity = new Vector3(unityX, rootBody.transform.position.y, unityZ);

            hasTarget = true;
            currentSpeed = 0f;
            stuckTimer = 0f;
            lastPosition = rootBody.transform.position;

            Debug.Log($"[{robotNamespace}] WaypointNav: target ROS({rosX:F2}, {rosY:F2}) → Unity({targetUnity.x:F2}, {targetUnity.z:F2})");
        }

        private void FixedUpdate()
        {
            if (rootBody == null || !hasTarget) return;

            Vector3 currentPos = rootBody.transform.position;
            Vector3 toTarget = targetUnity - currentPos;
            toTarget.y = 0f; // 수평 이동만
            float remainDist = toTarget.magnitude;

            // 도착 판정
            if (remainDist < arrivalThreshold)
            {
                hasTarget = false;
                currentSpeed = 0f;
                PublishNavResult(currentPos);
                Debug.Log($"[{robotNamespace}] WaypointNav: arrived (dist={remainDist:F3}m)");
                return;
            }

            // 속도 계산: 가속 → 순항 → 감속
            float desiredSpeed = maxSpeed;
            if (remainDist < decelDistance)
            {
                desiredSpeed = Mathf.Max(0.1f, maxSpeed * (remainDist / decelDistance));
            }

            float dt = Time.fixedDeltaTime;
            if (currentSpeed < desiredSpeed)
                currentSpeed = Mathf.Min(currentSpeed + acceleration * dt, desiredSpeed);
            else
                currentSpeed = desiredSpeed;

            Vector3 direction = toTarget.normalized;
            Vector3 displacement = direction * currentSpeed * dt;

            // TeleportRoot로 직접 이동
            rootBody.TeleportRoot(currentPos + displacement, fixedRotation);

            // stuck 체크: 일정 시간 동안 진전이 없으면 타이머 증가
            float moved = (rootBody.transform.position - lastPosition).magnitude;
            if (moved < 0.01f)
                stuckTimer += dt;
            else
                stuckTimer = 0f;

            lastPosition = rootBody.transform.position;

            if (stuckTimer >= stuckTimeout)
            {
                hasTarget = false;
                currentSpeed = 0f;
                PublishNavResult(currentPos, failed: true);
                Debug.LogWarning($"[{robotNamespace}] WaypointNav: stuck timeout ({stuckTimeout}s)");
            }
        }

        private void PublishNavResult(Vector3 unityPos, bool failed = false)
        {
            // Unity → ROS(SLAM map) 좌표 변환
            var msg = new PointMsg
            {
                x = unityPos.z + MAP_OFFSET_Z,       // unity_z + offset
                y = -(unityPos.x + MAP_OFFSET_X),     // -(unity_x + offset)
                z = failed ? -1.0 : 0.0  // z=-1: 실패, z=0: 성공
            };

            string resultTopic = $"/{robotNamespace}/nav_result";
            ros.Publish(resultTopic, msg);
        }
    }
}
