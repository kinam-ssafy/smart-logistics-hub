using UnityEngine;
using System.Collections;
using System.Collections.Generic;
using Unity.Robotics.ROSTCPConnector;
using RosMessageTypes.Sensor;

namespace GiraffeBot.ROS2
{
    /// <summary>
    /// Subscribes to sensor_msgs/JointState and drives ArticulationBody xDrive.target.
    /// Revolute joints: radian -> degree conversion applied.
    /// Prismatic joints: meter value used directly.
    ///
    /// ★ Drive 자동 구성:
    ///   Phase 1 (Start): stiffness/damping 즉시 설정 (관절 흘러내림 방지)
    ///   Phase 2 (FixedUpdate 2프레임 후): target을 현재 물리 위치로 설정 (폭발 방지)
    ///
    /// Attach to: logistics_robot_v5 root GameObject.
    /// </summary>
    public class ROS2JointStateSubscriber : MonoBehaviour
    {
        [Header("ROS2 Configuration")]
        public string topicName = "/robot_01/joint_cmds";

        [Header("Joint Mappings")]
        public List<JointMapping> jointMappings = new List<JointMapping>();

        [System.Serializable]
        public class JointMapping
        {
            [Tooltip("ROS2 JointState.name 배열에 들어오는 관절 이름")]
            public string rosJointName;

            [Tooltip("대응하는 Unity ArticulationBody")]
            public ArticulationBody articulationBody;

            [Tooltip("Prismatic 관절이면 체크 (미터 단위 그대로 사용)")]
            public bool isPrismatic;

            [Tooltip("xDrive 하한 (Prismatic=m, Revolute=deg). 기본 -180 또는 0")]
            public float lowerLimit = -180f;
            [Tooltip("xDrive 상한 (Prismatic=m, Revolute=deg). 기본 180 또는 5")]
            public float upperLimit = 180f;
        }

        [Header("Drive Configuration")]
        [Tooltip("시작 시 xDrive stiffness/damping 자동 구성")]
        public bool configureDrivesOnStart = true;
        [Tooltip("xDrive stiffness (높을수록 빠르게 목표 도달)")]
        public float driveStiffness = 500000f;
        [Tooltip("xDrive damping (진동 억제 — stiffness의 0.5~1배 권장, 높을수록 오버슈트 억제)")]
        public float driveDamping = 500000f;

        // name -> mapping lookup for O(1) access
        Dictionary<string, JointMapping> jointLookup;

        // 드라이브 target 구성 완료 여부 (구성 전에는 ROS 명령 무시)
        bool drivesReady = false;

        /// <summary>마지막 관절 명령 수신 시각 (Time.time)</summary>
        public float LastReceiveTime { get; private set; }
        /// <summary>수신된 관절 명령 총 횟수</summary>
        public int ReceivedCount { get; private set; }

        void Start()
        {
            // Build lookup dictionary
            jointLookup = new Dictionary<string, JointMapping>(jointMappings.Count);
            foreach (var mapping in jointMappings)
            {
                if (string.IsNullOrEmpty(mapping.rosJointName) || mapping.articulationBody == null)
                    continue;

                if (jointLookup.ContainsKey(mapping.rosJointName))
                {
                    Debug.LogWarning($"[JointStateSub] Duplicate ROS joint name: {mapping.rosJointName}");
                    continue;
                }

                jointLookup[mapping.rosJointName] = mapping;
            }

            // ★ 충돌 체크: C# LogisticsTaskSequencer가 enabled면 경고
            var csSeq = GetComponent<LogisticsTaskSequencer>();
            if (csSeq == null) csSeq = GetComponentInChildren<LogisticsTaskSequencer>();
            if (csSeq != null && csSeq.enabled)
            {
                Debug.LogError(
                    "[JointStateSub] !! LogisticsTaskSequencer가 enabled 상태입니다! " +
                    "Python 시퀀서 사용 시 반드시 DISABLE 하세요!");
            }

            // ★ Phase 1: stiffness/damping/limits 즉시 설정
            //   target은 아직 건드리지 않음 (현재 씬에 저장된 값 유지)
            if (configureDrivesOnStart && driveStiffness > 0)
            {
                foreach (var mapping in jointMappings)
                {
                    if (mapping.articulationBody == null) continue;
                    var ab = mapping.articulationBody;
                    var drive = ab.xDrive;
                    drive.stiffness = driveStiffness;
                    drive.damping = driveDamping;
                    drive.forceLimit = float.MaxValue;
                    drive.lowerLimit = mapping.lowerLimit;
                    drive.upperLimit = mapping.upperLimit;
                    ab.xDrive = drive;  // target은 기존값 유지
                }
                Debug.Log($"[JointStateSub] Phase 1: stiffness={driveStiffness} damping={driveDamping} + limits (target은 Phase 2에서 설정)");

                // ★ Phase 2: 물리 초기화 후 target을 현재 위치로 (코루틴)
                StartCoroutine(SetTargetsAfterPhysics());
            }
            else
            {
                drivesReady = true;
            }

            // ROS 구독
            var ros = ROSConnection.GetOrCreateInstance();
            ros.Subscribe<JointStateMsg>(topicName, OnJointStateReceived);

            Debug.Log($"[JointStateSub] Subscribed to {topicName}, mapped {jointLookup.Count} joints");
        }

        /// <summary>
        /// 물리 엔진이 jointPosition을 초기화한 후 target을 현재 위치로 설정.
        /// 이렇게 해야 Play 시작 시 관절이 현재 자세를 유지합니다.
        /// </summary>
        IEnumerator SetTargetsAfterPhysics()
        {
            // 물리 엔진이 최소 2스텝 돌아야 jointPosition이 정확
            yield return new WaitForFixedUpdate();
            yield return new WaitForFixedUpdate();

            foreach (var mapping in jointMappings)
            {
                if (mapping.articulationBody == null) continue;
                var ab = mapping.articulationBody;

                if (ab.dofCount == 0) continue;

                float currentPos = ab.jointPosition[0];
                var drive = ab.xDrive;
                drive.target = mapping.isPrismatic
                    ? currentPos
                    : currentPos * Mathf.Rad2Deg;
                ab.xDrive = drive;
            }

            // 진단 로그
            Debug.Log("[JointStateSub] ★ Phase 2: target = current position (after physics init)");
            foreach (var mapping in jointMappings)
            {
                if (mapping.articulationBody == null) continue;
                var ab = mapping.articulationBody;
                var drive = ab.xDrive;
                string type = mapping.isPrismatic ? "P" : "R";
                float curPos = ab.dofCount > 0 ? ab.jointPosition[0] : 0f;
                Debug.Log($"  [{mapping.rosJointName}] {ab.gameObject.name} " +
                          $"({type}) target={drive.target:F3} curPos={curPos:F4}");
            }

            drivesReady = true;
            Debug.Log("[JointStateSub] ★ Ready — ROS commands accepted");
        }

        void OnJointStateReceived(JointStateMsg msg)
        {
            // target 설정 완료 전에는 ROS 명령 무시
            if (!drivesReady) return;

            LastReceiveTime = Time.time;
            ReceivedCount++;

            if (msg.name == null || msg.position == null) return;

            int count = Mathf.Min(msg.name.Length, msg.position.Length);

            for (int i = 0; i < count; i++)
            {
                if (!jointLookup.TryGetValue(msg.name[i], out var mapping))
                    continue;

                var ab = mapping.articulationBody;
                if (ab == null) continue;

                float target;
                if (mapping.isPrismatic)
                {
                    target = (float)msg.position[i];
                }
                else
                {
                    target = (float)msg.position[i] * Mathf.Rad2Deg;
                }

                var drive = ab.xDrive;
                drive.target = target;
                ab.xDrive = drive;
            }
        }
    }
}
