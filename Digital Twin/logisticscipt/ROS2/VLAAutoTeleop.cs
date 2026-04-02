using System.Collections;
using System.Collections.Generic;
using UnityEngine;
using Unity.Robotics.ROSTCPConnector;
using RosMessageTypes.Sensor;

namespace GiraffeBot.ROS2
{
    /// <summary>
    /// 수동 튜닝용 관절 파라미터.
    /// useAutoTarget=true이면 armYaw, armElbow, wristRoll이 자동 계산으로 덮어씌워진다.
    /// approachHeight, taskHeight 등은 여전히 수동 튜닝.
    /// </summary>
    [System.Serializable]
    public class ArmPose
    {
        [Header("Revolute (degrees)")]
        [Tooltip("수평 회전 — autoTarget ON이면 IK로 자동 계산됨")]
        public float armYaw;
        [Tooltip("엘보 각도 — autoTarget ON이면 IK로 자동 계산됨")]
        public float armElbow;
        [Tooltip("손목 회전 — autoAlignWristRoll ON이면 자동 계산됨")]
        public float wristRoll;

        [Header("Prismatic (meters)")]
        [Tooltip("슬롯 높이")]
        public float slotCarriage;
        [Tooltip("상공 접근 높이 (arm_carriage)")]
        public float approachHeight = 1.5f;
        [Tooltip("작업 높이 (arm_carriage) — 항상 수동 튜닝값 사용")]
        public float taskHeight = 0.5f;
    }

    /// <summary>
    /// Object Pool에 등록할 물체 정보.
    /// 프리팹 + 파지 대칭 각도를 함께 설정.
    /// </summary>
    [System.Serializable]
    public class GraspableObjectEntry
    {
        public GameObject prefab;
        [Tooltip("파지 대칭 각도 (큐브=90, 직사각형=180, 원통/구=1)")]
        public float graspSymmetryDeg = 90f;
        [Tooltip("파지 너비 (m). 그리퍼가 잡을 부분의 실제 단면 폭. 0이면 메시에서 자동 측정")]
        public float gripWidth = 0f;
    }

    /// <summary>
    /// VLA Expert Data 자동 수집 파이프라인.
    ///
    /// [데이터 공장 모드]
    ///   1. 매 에피소드마다 pickObject를 랜덤 위치에 스폰
    ///   2. SCARA 2D IK로 armYaw + armElbow 자동 계산
    ///   3. SCARA 구조 반영하여 wristRoll 자동 정렬
    ///   4. 부드러운 Pick &amp; Place 시퀀스 실행
    ///   5. 무한 반복 → rosbag2로 녹화하면 대량 Expert Data
    ///
    /// [수동 모드]
    ///   useAutoTarget=false이면 기존처럼 Inspector의 ArmPose 값 사용
    /// </summary>
    public class VLAAutoTeleop : MonoBehaviour
    {
        // ━━━━━━━━━━━━━━━━━━━ ROS2 ━━━━━━━━━━━━━━━━━━━
        [Header("ROS2 Configuration")]
        public string topicName = "/robot_01/joint_cmds";
        public float publishRateHz = 30f;

        // ━━━━━━━━━━━━━━━━━━━ 보간 속도 ━━━━━━━━━━━━━━━━━━━
        [Header("Revolute Speed (deg/s)")]
        public float armYawSpeed = 45f;
        public float armElbowSpeed = 45f;
        public float wristRollSpeed = 60f;
        public float gripperSpeed = 90f;

        [Header("Prismatic Speed (m/s)")]
        public float armCarriageSpeed = 0.5f;
        public float slotCarriageSpeed = 0.5f;

        // ━━━━━━━━━━━━━━━━━━━ 관절 한계 ━━━━━━━━━━━━━━━━━━━
        [Header("Revolute Limits (degrees)")]
        public float armYawMin = -120f;
        public float armYawMax = 120f;
        public float armElbowMin = -180f;
        public float armElbowMax = 180f;
        public float wristRollMin = -180f;
        public float wristRollMax = 180f;
        public float gripperRightMax = 120f;
        public float gripperLeftMin = -120f;

        [Header("Prismatic Limits (meters)")]
        public float armCarriageMin = 0f;
        public float armCarriageMax = 3f;
        public float slotCarriageMin = 0f;
        public float slotCarriageMax = 3f;

        // ━━━━━━━━━━━━━━━━━━━ Auto Target ━━━━━━━━━━━━━━━━━━━
        [Header("━━━ Auto Target (자동 좌표 계산) ━━━")]
        [Tooltip("ON: SCARA IK로 armYaw + armElbow 자동 계산\nOFF: ArmPose 값 그대로 사용")]
        public bool useAutoTarget = true;

        [Tooltip("집을 오브젝트 (큐브 등)")]
        public Transform pickObject;
        [Tooltip("놓을 위치 (빈 GameObject 또는 토트)")]
        public Transform placeTarget;
        [Tooltip("로봇 베이스 (좌표 기준점 — 로봇 회전 보정용)")]
        public Transform robotBase;
        [Tooltip("arm_yaw 조인트 Transform (yaw 회전 피벗 기준점)")]
        public Transform armYawJoint;

        [Header("━━━ Object Pool (다양한 물체) ━━━")]
        [Tooltip("물체 프리팹 목록. 비어있으면 pickObject 단독 사용")]
        public List<GraspableObjectEntry> objectPool = new List<GraspableObjectEntry>();

        [Header("━━━ Adaptive Gripper ━━━")]
        [Tooltip("적응형 그리퍼 사용 (OFF면 gripperRightMax 그대로)")]
        public bool useAdaptiveGripper = true;
        [Tooltip("그리퍼 최대 벌림 시 실제 폭 (m)")]
        public float gripperFullOpenWidth = 0.20f;
        [Tooltip("물체 대비 벌림 여유 배수 (1.5 = 50% 더 벌림)")]
        public float gripperOpenMultiplier = 1.5f;
        [Tooltip("최소 그리퍼 벌림 각도")]
        public float gripperMinOpenAngle = 15f;
        [Tooltip("기준 물체 너비 (m) — 이 너비에서 referenceCloseAngle이 잘 잡힘")]
        public float referenceGripWidth = 0.05f;
        [Tooltip("기준 닫힘 각도 (도) — 큐브(기준 물체)를 잡을 때의 검증된 값")]
        public float referenceCloseAngle = 9f;

        [Header("━━━ Anti-Rolling Physics ━━━")]
        [Tooltip("스폰 물체 마찰 계수 (구형 물체 굴러감 방지)")]
        public float spawnFriction = 1.5f;
        [Tooltip("스폰 물체 회전 감쇠 (높을수록 빨리 멈춤)")]
        public float spawnAngularDrag = 10f;

        [Header("━━━ SCARA 링크 길이 (IK용) ━━━")]
        [Tooltip("Link1: arm_yaw → arm_elbow 수평 거리 (m)")]
        public float linkLength1 = 0.926f;
        [Tooltip("Link2: arm_elbow → wrist 수평 거리 (m)")]
        public float linkLength2 = 0.490f;

        [Header("━━━ Wrist Roll 자동 정렬 ━━━")]
        [Tooltip("물체 Y회전에 맞춰 wristRoll 자동 정렬 (SCARA: yaw+elbow 반영)")]
        public bool autoAlignWristRoll = true;
        [Tooltip("물체 대칭 각도 (큐브=90, 직사각형=180, 원통형=1)")]
        public float graspSymmetryDeg = 90f;
        [Tooltip("그리퍼 장착 오프셋 (미세 조정용)")]
        public float wristRollMountOffset = 0f;

        // ━━━━━━━━━━━━━━━━━━━ Randomization ━━━━━━━━━━━━━━━━━━━
        [Header("━━━ Randomization (위치 랜덤화) ━━━")]
        [Tooltip("매 에피소드마다 pickObject 위치를 랜덤 배치")]
        public bool randomizePick = true;

        [Tooltip("랜덤 스폰 중심 (월드 좌표). (0,0,0)이면 pickObject 초기 위치 사용")]
        public Vector3 spawnCenter;
        [Tooltip("X, Z 랜덤 범위 (±)")]
        public Vector2 spawnRange = new Vector2(0.1f, 0.1f);
        [Tooltip("Y축 회전 랜덤화 (0~360)")]
        public bool randomizeRotation = false;
        [Tooltip("주변 방해물 물체 수 (0=타겟만, 3~4=다중)")]
        public int distractorCount = 0;
        [Tooltip("방해물이 pick 타겟으로부터 떨어지는 거리 범위 (m)")]
        public float distractorSpacingZ = 0.10f;

        [Header("━━━ Lighting Randomization ━━━")]
        [Tooltip("에피소드마다 조도 랜덤화")]
        public bool randomizeLighting = true;
        [Tooltip("Directional Light intensity 범위")]
        public Vector2 lightIntensityRange = new Vector2(0.6f, 1.4f);
        [Tooltip("색온도 변화 범위 (Kelvin 오프셋, ±)")]
        public float colorTempVariation = 500f;

        // ━━━━━━━━━━━━━━━━━━━ 포즈 (수동 튜닝) ━━━━━━━━━━━━━━━━━━━
        [Header("━━━ Pick Pose (수동 튜닝 파라미터) ━━━")]
        public ArmPose pickPose = new ArmPose
        {
            armYaw = 30f, armElbow = 45f, wristRoll = 0f,
            slotCarriage = 0f, approachHeight = 1.5f, taskHeight = 0.5f
        };

        [Header("━━━ Place Pose (수동 튜닝 파라미터) ━━━")]
        public ArmPose placePose = new ArmPose
        {
            armYaw = -30f, armElbow = 45f, wristRoll = 0f,
            slotCarriage = 0f, approachHeight = 1.5f, taskHeight = 0.5f
        };

        // ━━━━━━━━━━━━━━━━━━━ 시퀀스 ━━━━━━━━━━━━━━━━━━━
        [Header("Sequence Settings")]
        [Tooltip("Play 시 자동 시작")]
        public bool autoStartOnPlay = true;
        [Tooltip("완료 후 무한 반복 (데이터 공장 모드)")]
        public bool loopSequence = true;

        [Header("도달 판정 임계값")]
        public float revoluteThreshold = 0.5f;
        public float prismaticThreshold = 0.01f;

        // ━━━━━━━━━━━━━━━━━━━ 상태 모니터 ━━━━━━━━━━━━━━━━━━━
        [Header("── Status (Read-Only) ──")]
        [SerializeField] string currentState = "Idle";
        [SerializeField] int currentStateIndex = -1;
        [SerializeField] bool isRunning;
        [SerializeField] int episodeCount;

        // ── 현재 관절값 ──
        float armYaw, armElbow, wristRoll;
        float armCarriage, slotCarriage;
        float gripperRight, gripperLeft;

        // ── Object Pool 런타임 상태 ──
        GameObject spawnedInstance;           // 단일 스폰 (하위 호환)
        List<GameObject> spawnedInstances = new List<GameObject>(); // 다중 스폰
        int poolIndex = 0;                   // 순차 스폰 인덱스
        Transform originalPickObject;
        float currentGripperOpenAngle;
        float currentGripperCloseAngle = 9f;
        float currentObjectGripWidth;
        float currentGraspSymmetry;
        PhysicMaterial antiRollMaterial;
        bool hasStarted;

        // ── 에피소드 성공 판별 ──
        [HideInInspector] public bool lastEpisodeSuccess;
        [Tooltip("Place 성공 판정 거리 (m)")]
        public float placeSuccessRadius = 0.15f;

        // ── Sticky Grip (물체 부착/해제) ──
        bool stickyGripActive;
        Transform stickyGripParent;  // 그리퍼 손가락 중간 지점
        Vector3 stickyLocalPos;
        Quaternion stickyLocalRot;
        Rigidbody stickyRb;

        // ── 목표 관절값 ──
        float targetArmYaw, targetArmElbow, targetWristRoll;
        float targetArmCarriage, targetSlotCarriage;
        bool  targetGripClosed;

        // ── ROS ──
        ROSConnection ros;
        float publishPeriod;
        float lastPublishTime;

        static readonly string[] jointNames =
        {
            "slot_carriage", "arm_carriage", "arm_yaw",
            "arm_elbow", "wrist_roll",
            "gripper_right", "gripper_left",
            "gripper_right2", "gripper_left2"
        };
        JointStateMsg msg;

        // ================================================================
        //  SCARA 2D Inverse Kinematics
        // ================================================================

        /// <summary>
        /// SCARA 2D IK: 타겟 위치로부터 armYaw(θ1)과 armElbow(θ2)를 동시에 계산.
        ///
        /// 이 로봇은 θ2=0일 때 Link2가 Link1 반대 방향(fold-back)이므로:
        ///   Forward Kinematics:
        ///     x = L1·sin(θ1) − L2·sin(θ1+θ2)
        ///     z = L1·cos(θ1) − L2·cos(θ1+θ2)
        ///
        ///   Inverse Kinematics (제2 코사인 법칙):
        ///     D² = L1² + L2² − 2·L1·L2·cos(θ2)
        ///     θ2 = −acos((L1²+L2²−D²) / (2·L1·L2))
        ///     θ1 = φ + atan2(L2·sin(θ2), L1−L2·cos(θ2))
        ///       여기서 φ = atan2(tx, tz)
        /// </summary>
        bool SolveSCARA_IK(Vector3 targetPos, out float yaw, out float elbow)
        {
            yaw = 0f;
            elbow = 0f;

            // arm_yaw 피벗 위치 (없으면 robotBase fallback)
            Vector3 pivotWorld = (armYawJoint != null) ? armYawJoint.position : robotBase.position;

            // 월드 → 로봇 로컬 좌표 변환
            Vector3 localTarget = robotBase.InverseTransformPoint(targetPos);
            Vector3 localPivot  = robotBase.InverseTransformPoint(pivotWorld);

            float tx = localTarget.x - localPivot.x;
            float tz = localTarget.z - localPivot.z;
            float D  = Mathf.Sqrt(tx * tx + tz * tz);

            float L1 = linkLength1;
            float L2 = linkLength2;

            // ── 도달 범위 검사 ──
            float Dmax = L1 + L2;
            float Dmin = Mathf.Abs(L1 - L2);
            if (D > Dmax)
            {
                Debug.LogWarning($"[AutoTeleop] IK: D={D:F3}m > Dmax={Dmax:F3}m (도달 불가, 최대로 뻗음)");
                D = Dmax - 0.001f;
            }
            else if (D < Dmin)
            {
                Debug.LogWarning($"[AutoTeleop] IK: D={D:F3}m < Dmin={Dmin:F3}m (너무 가까움, 최소로 접음)");
                D = Dmin + 0.001f;
            }

            // ── θ2 (엘보): 제2 코사인 법칙 — 두 해 모두 계산 ──
            float cosTheta2 = (L1 * L1 + L2 * L2 - D * D) / (2f * L1 * L2);
            cosTheta2 = Mathf.Clamp(cosTheta2, -1f, 1f);
            float theta2Neg = -Mathf.Acos(cosTheta2); // 해 1: 음수 엘보
            float theta2Pos =  Mathf.Acos(cosTheta2); // 해 2: 양수 엘보

            float phi = Mathf.Atan2(tx, tz);

            // ── θ1 (yaw): 각 해에 대해 yaw 계산 ──
            float betaNeg = Mathf.Atan2(L2 * Mathf.Sin(theta2Neg), L1 - L2 * Mathf.Cos(theta2Neg));
            float yawNeg  = (phi + betaNeg) * Mathf.Rad2Deg;

            float betaPos = Mathf.Atan2(L2 * Mathf.Sin(theta2Pos), L1 - L2 * Mathf.Cos(theta2Pos));
            float yawPos  = (phi + betaPos) * Mathf.Rad2Deg;

            // ── 최적 해 선택: |θ1|이 작은 쪽 (베이스 회전 최소화) ──
            if (Mathf.Abs(yawNeg) <= Mathf.Abs(yawPos))
            {
                yaw   = yawNeg;
                elbow = theta2Neg * Mathf.Rad2Deg;
            }
            else
            {
                yaw   = yawPos;
                elbow = theta2Pos * Mathf.Rad2Deg;
            }

            Debug.Log($"[AutoTeleop] IK: D={D:F3}m φ={phi * Mathf.Rad2Deg:F1}° → θ1(yaw)={yaw:F1}° θ2(elbow)={elbow:F1}° [sol1: yaw={yawNeg:F1}° sol2: yaw={yawPos:F1}°]");
            return true;
        }

        // ================================================================
        //  Wrist Roll 자동 정렬 (SCARA 구조 반영)
        // ================================================================

        /// <summary>
        /// SCARA 구조에서 End-effector의 수평 회전각 = armYaw + armElbow.
        /// 이를 기반으로 물체 면에 그리퍼를 정렬하는 wristRoll 계산.
        /// </summary>
        float CalculateWristRoll(float armYawDeg, float armElbowDeg, Transform targetObj)
        {
            if (targetObj == null) return 0f;

            // SCARA: End-effector 수평 회전각 = θ1 + θ2
            float armTotalYRot = armYawDeg + armElbowDeg;

            // 물체의 Y회전 (로봇 로컬 기준)
            float objectYRot = targetObj.eulerAngles.y;
            if (robotBase != null)
                objectYRot -= robotBase.eulerAngles.y;

            // 그리퍼 축과 물체 면 사이의 상대 각도
            float relative = objectYRot - armTotalYRot - wristRollMountOffset;
            // [-180, 180] 정규화
            relative = Mathf.Repeat(relative + 180f, 360f) - 180f;

            // 가장 가까운 대칭 각도로 스냅 → 나머지가 필요한 wristRoll
            float sym = Mathf.Max(currentGraspSymmetry, 1f);
            float roll = relative - Mathf.Round(relative / sym) * sym;

            Debug.Log($"[AutoTeleop] WristRoll: objY={targetObj.eulerAngles.y:F1}° armTotal(yaw+elbow)={armTotalYRot:F1}° → relative={relative:F1}° → roll={roll:F1}°");
            return roll;
        }

        // ================================================================
        //  Randomization
        // ================================================================

        void RandomizeLighting()
        {
            if (!randomizeLighting) return;

            var sun = RenderSettings.sun;
            if (sun == null)
            {
                // Directional Light 자동 탐색
                foreach (var light in FindObjectsOfType<Light>())
                    if (light.type == LightType.Directional) { sun = light; break; }
            }
            if (sun == null) return;

            sun.intensity = Random.Range(lightIntensityRange.x, lightIntensityRange.y);

            // 색온도 변화: 약간 따뜻/차갑게
            float baseTemp = 6500f; // 기본 일광
            float temp = baseTemp + Random.Range(-colorTempVariation, colorTempVariation);
            sun.colorTemperature = temp;

            Debug.Log($"[AutoTeleop] Lighting: intensity={sun.intensity:F2}, colorTemp={temp:F0}K");
        }

        /// <summary>
        /// pickObject를 spawnCenter 근처 랜덤 위치로 이동.
        /// objectPool이 있으면 랜덤 프리팹 선택 후 인스턴스 교체.
        /// </summary>
        void RandomizePickObject()
        {
            // ── 이전 인스턴스 정리 ──
            foreach (var go in spawnedInstances)
                if (go != null) Destroy(go);
            spawnedInstances.Clear();
            if (spawnedInstance != null) { Destroy(spawnedInstance); spawnedInstance = null; }

            // 원본 pickObject 숨기기
            if (originalPickObject != null && originalPickObject.gameObject.activeSelf)
                originalPickObject.gameObject.SetActive(false);

            // ── Object Pool에서 순차 선택 ──
            if (objectPool.Count > 0)
            {
                int idx = poolIndex % objectPool.Count;
                poolIndex++;
                var entry = objectPool[idx];

                // ── 1. Pick 타겟: spawnRange 안에 스폰 ──
                float tx = spawnCenter.x + Random.Range(-spawnRange.x, spawnRange.x);
                float tz = spawnCenter.z + Random.Range(-spawnRange.y, spawnRange.y);
                float tY = spawnCenter.y;
                if (Physics.Raycast(new Vector3(tx, spawnCenter.y + 1f, tz), Vector3.down, out RaycastHit hit0, 3f))
                    tY = hit0.point.y + 0.01f;

                Quaternion tRot = randomizeRotation
                    ? Quaternion.Euler(0f, Random.Range(0f, 360f), 0f)
                    : Quaternion.identity;

                var targetObj = Instantiate(entry.prefab, new Vector3(tx, tY, tz), tRot);
                ApplyAntiRollPhysics(targetObj);
                spawnedInstances.Add(targetObj);

                spawnedInstance = targetObj;
                pickObject = targetObj.transform;
                currentGraspSymmetry = entry.graspSymmetryDeg;
                currentObjectGripWidth = entry.gripWidth;
                ComputeGripperAngles(targetObj);

                // ── 2. 방해물: pick 타겟 기준 Z축 위아래로 일정 간격 스폰 ──
                for (int i = 0; i < distractorCount; i++)
                {
                    // i=0 → +Z, i=1 → -Z, i=2 → +2Z, i=3 → -2Z, ...
                    int rank = (i / 2) + 1;
                    float sign = (i % 2 == 0) ? 1f : -1f;
                    float dz = tz + sign * rank * distractorSpacingZ;
                    float dx = tx;
                    float dY = spawnCenter.y;
                    if (Physics.Raycast(new Vector3(dx, spawnCenter.y + 1f, dz), Vector3.down, out RaycastHit hitD, 3f))
                        dY = hitD.point.y + 0.01f;

                    Quaternion dRot = randomizeRotation
                        ? Quaternion.Euler(0f, Random.Range(0f, 360f), 0f)
                        : Quaternion.identity;

                    var distractor = Instantiate(entry.prefab, new Vector3(dx, dY, dz), dRot);
                    ApplyAntiRollPhysics(distractor);
                    spawnedInstances.Add(distractor);
                }

                Debug.Log($"[AutoTeleop] 물체 스폰: [{idx}] {entry.prefab.name}, pick='{targetObj.name}' + 방해물 {distractorCount}개, sym={entry.graspSymmetryDeg}°, open={currentGripperOpenAngle:F1}° close={currentGripperCloseAngle:F1}°");
            }
            else
            {
                // Pool 없으면 기존 pickObject 이동
                if (pickObject == null) return;

                float x = spawnCenter.x + Random.Range(-spawnRange.x, spawnRange.x);
                float z = spawnCenter.z + Random.Range(-spawnRange.y, spawnRange.y);
                float spawnY = spawnCenter.y;
                if (Physics.Raycast(new Vector3(x, spawnCenter.y + 1f, z), Vector3.down, out RaycastHit hit, 3f))
                    spawnY = hit.point.y + 0.01f;

                pickObject.position = new Vector3(x, spawnY, z);
                if (randomizeRotation)
                    pickObject.rotation = Quaternion.Euler(0f, Random.Range(0f, 360f), 0f);

                currentGraspSymmetry = graspSymmetryDeg;
                currentObjectGripWidth = 0f;
                ComputeGripperAngles(pickObject.gameObject);

                var rb = pickObject.GetComponent<Rigidbody>();
                if (rb != null) { rb.velocity = Vector3.zero; rb.angularVelocity = Vector3.zero; }

                Debug.Log($"[AutoTeleop] 물체 랜덤 배치: ({x:F3}, {spawnY:F3}, {z:F3}), rot={pickObject.eulerAngles.y:F1}°");
            }
        }

        /// <summary>
        /// 물체의 파지 너비를 Collider 형상에서 직접 계산합니다.
        /// BoxCollider → size×lossyScale (회전 무관, 정확)
        /// SphereCollider → 지름
        /// 기타 → Raycast fallback
        /// </summary>
        float MeasureObjectWidth(GameObject obj)
        {
            Physics.SyncTransforms();

            Collider[] cols = obj.GetComponentsInChildren<Collider>();
            if (cols.Length == 0) return gripperFullOpenWidth;

            // Collider 형상에서 직접 계산 (회전 무관)
            Collider primary = cols[0];
            float width;

            if (primary is BoxCollider box)
            {
                Vector3 actualSize = Vector3.Scale(box.size, box.transform.lossyScale);
                width = Mathf.Min(actualSize.x, actualSize.z); // 수평 최소 폭
                Debug.Log($"[AutoTeleop] MeasureWidth(Box): size=({actualSize.x:F3},{actualSize.y:F3},{actualSize.z:F3}) → {width:F3}m");
            }
            else if (primary is SphereCollider sphere)
            {
                float maxScale = Mathf.Max(sphere.transform.lossyScale.x, sphere.transform.lossyScale.z);
                width = sphere.radius * 2f * maxScale;
                Debug.Log($"[AutoTeleop] MeasureWidth(Sphere): → {width:F3}m");
            }
            else if (primary is CapsuleCollider capsule)
            {
                float maxScale = Mathf.Max(capsule.transform.lossyScale.x, capsule.transform.lossyScale.z);
                width = capsule.radius * 2f * maxScale;
                Debug.Log($"[AutoTeleop] MeasureWidth(Capsule): → {width:F3}m");
            }
            else
            {
                // MeshCollider 등: raycast fallback
                Bounds combined = cols[0].bounds;
                for (int i = 1; i < cols.Length; i++)
                    combined.Encapsulate(cols[i].bounds);

                float probeRange = combined.extents.magnitude + 0.1f;
                float widthX = ProbeAxisWidth(combined.center, Vector3.right, probeRange, obj);
                float widthZ = ProbeAxisWidth(combined.center, Vector3.forward, probeRange, obj);

                if (widthX > 0f && widthZ > 0f) width = Mathf.Min(widthX, widthZ);
                else if (widthX > 0f) width = widthX;
                else if (widthZ > 0f) width = widthZ;
                else width = Mathf.Min(combined.size.x, combined.size.z);

                Debug.Log($"[AutoTeleop] MeasureWidth(Raycast): X={widthX:F3}m Z={widthZ:F3}m → {width:F3}m");
            }

            return Mathf.Max(width, 0.01f);
        }

        float ProbeAxisWidth(Vector3 center, Vector3 axis, float range, GameObject target)
        {
            Vector3 from1 = center - axis * range;
            Vector3 from2 = center + axis * range;

            float d1 = FindTargetHitDist(from1, axis, range * 2f, target);
            float d2 = FindTargetHitDist(from2, -axis, range * 2f, target);

            if (d1 >= 0f && d2 >= 0f)
                return (range * 2f) - d1 - d2;
            return -1f;
        }

        float FindTargetHitDist(Vector3 origin, Vector3 dir, float maxDist, GameObject target)
        {
            RaycastHit[] hits = Physics.RaycastAll(origin, dir, maxDist);
            float closest = -1f;
            foreach (var hit in hits)
            {
                if (hit.transform == target.transform || hit.transform.IsChildOf(target.transform))
                {
                    if (closest < 0f || hit.distance < closest)
                        closest = hit.distance;
                }
            }
            return closest;
        }

        /// <summary>
        /// 물체 크기 기반 그리퍼 벌림/닫힘 각도 계산.
        /// currentObjectGripWidth > 0 이면 직접 사용, 아니면 메시 자동 측정.
        /// </summary>
        void ComputeGripperAngles(GameObject obj)
        {
            if (!useAdaptiveGripper)
            {
                currentGripperOpenAngle = gripperRightMax;
                currentGripperCloseAngle = 9f;
                return;
            }

            // gripWidth 직접 지정 우선, 없으면 메시 측정
            float objWidth = currentObjectGripWidth > 0f
                ? currentObjectGripWidth
                : MeasureObjectWidth(obj);

            float fraction = objWidth / Mathf.Max(gripperFullOpenWidth, 0.01f);

            // 벌림: 물체보다 여유있게
            currentGripperOpenAngle = fraction * gripperRightMax * gripperOpenMultiplier;
            currentGripperOpenAngle = Mathf.Clamp(currentGripperOpenAngle, gripperMinOpenAngle, gripperRightMax);

            // 닫힘: 비례 계산 (순수 선형 + 미세 squeeze)
            float ratio = objWidth / Mathf.Max(referenceGripWidth, 0.001f);
            currentGripperCloseAngle = referenceCloseAngle * ratio * 0.97f;
            currentGripperCloseAngle = Mathf.Clamp(currentGripperCloseAngle, 2f, currentGripperOpenAngle - 5f);

            Debug.Log($"[AutoTeleop] Gripper: width={objWidth:F3}m → open={currentGripperOpenAngle:F1}° close={currentGripperCloseAngle:F1}° (ref={referenceGripWidth:F3}m@{referenceCloseAngle:F1}°)");
        }

        /// <summary>높은 마찰력 + 회전 감쇠로 물체 굴러감 방지</summary>
        void ApplyAntiRollPhysics(GameObject obj)
        {
            var rb = obj.GetComponent<Rigidbody>();
            if (rb == null) rb = obj.AddComponent<Rigidbody>();
            rb.angularDrag = spawnAngularDrag;
            rb.velocity = Vector3.zero;
            rb.angularVelocity = Vector3.zero;

            foreach (var col in obj.GetComponentsInChildren<Collider>())
                col.material = antiRollMaterial;
        }

        // ================================================================
        //  Sticky Grip — 물체 부착/해제
        // ================================================================

        /// <summary>
        /// 그리퍼가 닫힌 후 호출. 물체를 kinematic으로 만들고 wrist에 고정.
        /// 물리 그립 실패와 무관하게 100% 부착 보장.
        /// </summary>
        void StickyAttach()
        {
            if (pickObject == null) return;

            stickyRb = pickObject.GetComponent<Rigidbody>();
            if (stickyRb != null)
            {
                stickyRb.velocity = Vector3.zero;
                stickyRb.angularVelocity = Vector3.zero;
                stickyRb.isKinematic = true;
            }

            // 물체 콜라이더 비활성화 (그리퍼와 물리 충돌 방지 → 로봇 흔들림 제거)
            foreach (var col in pickObject.GetComponentsInChildren<Collider>())
                col.enabled = false;

            // wrist_roll 기준으로 상대 위치/회전 저장
            Transform wrist = FindWristTransform();
            stickyGripParent = wrist != null ? wrist : armYawJoint;
            if (stickyGripParent != null)
            {
                stickyLocalPos = stickyGripParent.InverseTransformPoint(pickObject.position);
                stickyLocalRot = Quaternion.Inverse(stickyGripParent.rotation) * pickObject.rotation;
            }

            stickyGripActive = true;
            Debug.Log($"[AutoTeleop] StickyAttach: '{pickObject.name}' → 부착됨 (collider OFF)");
        }

        /// <summary>Place 직전 호출. 부착 해제하여 자연 낙하.</summary>
        void StickyDetach()
        {
            if (!stickyGripActive) return;

            // 콜라이더 복원
            if (pickObject != null)
                foreach (var col in pickObject.GetComponentsInChildren<Collider>())
                    col.enabled = true;

            if (stickyRb != null)
                stickyRb.isKinematic = false;

            stickyGripActive = false;
            stickyRb = null;
            Debug.Log($"[AutoTeleop] StickyDetach: 해제됨 (collider ON)");
        }

        /// <summary>FixedUpdate에서 호출. 부착된 물체를 wrist 따라가게 함.</summary>
        void UpdateStickyGrip()
        {
            if (!stickyGripActive || pickObject == null || stickyGripParent == null) return;
            pickObject.position = stickyGripParent.TransformPoint(stickyLocalPos);
            pickObject.rotation = stickyGripParent.rotation * stickyLocalRot;
        }

        /// <summary>
        /// Place 후 물체가 placeTarget(customer box) 근처에 있는지 확인.
        /// </summary>
        bool CheckPlaceSuccess()
        {
            if (pickObject == null || placeTarget == null) return false;

            float dist = Vector3.Distance(pickObject.position, placeTarget.position);
            bool success = dist <= placeSuccessRadius;
            Debug.Log($"[AutoTeleop] PlaceCheck: dist={dist:F3}m (threshold={placeSuccessRadius:F2}m) → {(success ? "SUCCESS" : "FAIL")}");
            return success;
        }

        Transform FindWristTransform()
        {
            Transform searchRoot = robotBase != null ? robotBase : transform;
            foreach (var t in searchRoot.GetComponentsInChildren<Transform>())
            {
                string n = t.gameObject.name.ToLower();
                if (n.Contains("wrist_roll")) return t;
            }
            return armYawJoint;
        }

        // ================================================================
        //  ResolveTargets (IK + WristRoll 통합)
        // ================================================================

        /// <summary>
        /// ArmPose에서 최종 관절값을 꺼낸다.
        /// useAutoTarget → SCARA IK로 yaw, elbow 자동 계산.
        /// autoAlignWristRoll → SCARA 구조(yaw+elbow) 반영하여 wristRoll 자동 계산.
        /// </summary>
        void ResolveTargets(ArmPose pose, Vector3 objectPos, Transform targetObj,
            out float yaw, out float elbow, out float roll,
            out float approachH, out float taskH, out float slotH)
        {
            slotH     = pose.slotCarriage;
            approachH = pose.approachHeight;
            taskH     = pose.taskHeight;

            // ── yaw + elbow: SCARA IK 또는 수동값 ──
            if (useAutoTarget && robotBase != null)
            {
                SolveSCARA_IK(objectPos, out yaw, out elbow);
            }
            else
            {
                yaw   = pose.armYaw;
                elbow = pose.armElbow;
            }

            // ── wristRoll: SCARA 구조(yaw+elbow) 반영 자동 정렬 또는 수동값 ──
            if (autoAlignWristRoll && targetObj != null)
                roll = CalculateWristRoll(yaw, elbow, targetObj);
            else
                roll = pose.wristRoll;
        }

        // ================================================================
        //  Lifecycle
        // ================================================================

        void Start()
        {
            publishPeriod = 1f / publishRateHz;

            ros = ROSConnection.GetOrCreateInstance();
            ros.RegisterPublisher<JointStateMsg>(topicName);

            msg = new JointStateMsg();
            msg.name = jointNames;
            msg.position = new double[9];

            // 원본 pickObject 보존 (Object Pool 사용 시 비활성화용)
            originalPickObject = pickObject;

            // spawnCenter 자동 초기화: (0,0,0)이면 pickObject 초기 위치 사용
            if (spawnCenter == Vector3.zero && pickObject != null)
                spawnCenter = pickObject.position;

            if (useAutoTarget)
            {
                if (pickObject == null)  Debug.LogWarning("[AutoTeleop] pickObject 미설정!");
                if (placeTarget == null) Debug.LogWarning("[AutoTeleop] placeTarget 미설정!");
                if (robotBase == null)   Debug.LogWarning("[AutoTeleop] robotBase 미설정!");
                if (armYawJoint == null) Debug.LogWarning("[AutoTeleop] armYawJoint 미설정! robotBase를 피벗으로 사용 (정확도 저하)");

                float Dmax = linkLength1 + linkLength2;
                float Dmin = Mathf.Abs(linkLength1 - linkLength2);
                Debug.Log($"[AutoTeleop] SCARA IK: L1={linkLength1:F3}m, L2={linkLength2:F3}m, reach=[{Dmin:F3}, {Dmax:F3}]m");
            }

            episodeCount = 0;
            currentGripperOpenAngle = gripperRightMax;
            currentGraspSymmetry = graspSymmetryDeg;

            // Anti-roll PhysicMaterial 생성
            antiRollMaterial = new PhysicMaterial("AntiRoll");
            antiRollMaterial.staticFriction = spawnFriction;
            antiRollMaterial.dynamicFriction = spawnFriction;
            antiRollMaterial.frictionCombine = PhysicMaterialCombine.Maximum;
            antiRollMaterial.bounciness = 0f;
            antiRollMaterial.bounceCombine = PhysicMaterialCombine.Minimum;

            Debug.Log($"[AutoTeleop] autoTarget={useAutoTarget}, randomize={randomizePick}, loop={loopSequence}, objectPool={objectPool.Count}");

            hasStarted = true;

            if (autoStartOnPlay)
                StartCoroutine(RunEpisodeLoop());
        }

        void OnEnable()
        {
            // Start() 이후 재활성화 시 에피소드 루프 재시작
            if (hasStarted && autoStartOnPlay)
                StartCoroutine(RunEpisodeLoop());
        }

        void OnDisable()
        {
            StopAllCoroutines();
            isRunning = false;
            currentState = "Disabled";
        }

        void OnDestroy()
        {
            StickyDetach();
            foreach (var go in spawnedInstances)
                if (go != null) Destroy(go);
            spawnedInstances.Clear();
            if (spawnedInstance != null)
                Destroy(spawnedInstance);
            if (antiRollMaterial != null)
                Destroy(antiRollMaterial);
            if (originalPickObject != null)
                originalPickObject.gameObject.SetActive(true);
        }

        void Update()
        {
            float dt = Time.deltaTime;

            // ── 부드러운 보간 ──
            armYaw       = Mathf.MoveTowards(armYaw,       targetArmYaw,       armYawSpeed * dt);
            armElbow     = Mathf.MoveTowards(armElbow,     targetArmElbow,     armElbowSpeed * dt);
            wristRoll    = Mathf.MoveTowards(wristRoll,    targetWristRoll,    wristRollSpeed * dt);
            armCarriage  = Mathf.MoveTowards(armCarriage,  targetArmCarriage,  armCarriageSpeed * dt);
            slotCarriage = Mathf.MoveTowards(slotCarriage, targetSlotCarriage, slotCarriageSpeed * dt);

            // ── 그리퍼 보간 ──
            if (targetGripClosed)
            {
                float closeR = useAdaptiveGripper ? currentGripperCloseAngle : 9f;
                float closeL = useAdaptiveGripper ? -currentGripperCloseAngle : -9f;
                gripperRight = Mathf.MoveTowards(gripperRight, closeR, gripperSpeed * dt);
                gripperLeft  = Mathf.MoveTowards(gripperLeft,  closeL, gripperSpeed * dt);
            }
            else
            {
                float openR = useAdaptiveGripper ? currentGripperOpenAngle : gripperRightMax;
                float openL = useAdaptiveGripper ? -currentGripperOpenAngle : gripperLeftMin;
                gripperRight = Mathf.MoveTowards(gripperRight, openR, gripperSpeed * dt);
                gripperLeft  = Mathf.MoveTowards(gripperLeft,  openL, gripperSpeed * dt);
            }

            // ── Clamp ──
            armYaw       = Mathf.Clamp(armYaw,       armYawMin,       armYawMax);
            armElbow     = Mathf.Clamp(armElbow,     armElbowMin,     armElbowMax);
            wristRoll    = Mathf.Clamp(wristRoll,    wristRollMin,    wristRollMax);
            armCarriage  = Mathf.Clamp(armCarriage,  armCarriageMin,  armCarriageMax);
            slotCarriage = Mathf.Clamp(slotCarriage, slotCarriageMin, slotCarriageMax);

            // ── Sticky Grip 추적 ──
            UpdateStickyGrip();

            // ── 30Hz Publish ──
            if (Time.time - lastPublishTime >= publishPeriod)
            {
                Publish();
                lastPublishTime = Time.time;
            }
        }

        // ================================================================
        //  Episode Loop
        // ================================================================

        IEnumerator RunEpisodeLoop()
        {
            do
            {
                episodeCount++;
                Debug.Log($"[AutoTeleop] ═══════ Episode {episodeCount} ═══════");

                RandomizeLighting();

                if (randomizePick && useAutoTarget)
                    RandomizePickObject();
                else if (pickObject != null && useAdaptiveGripper)
                    ComputeGripperAngles(pickObject.gameObject);

                yield return RunPickAndPlace();

                if (loopSequence)
                    yield return new WaitForSeconds(2f);

            } while (loopSequence);
        }

        IEnumerator RunPickAndPlace()
        {
            isRunning = true;

            // ── 에피소드 시작 시 좌표 계산 ──
            Vector3 pickPos  = (pickObject != null)  ? pickObject.position  : Vector3.zero;
            Vector3 placePos = (placeTarget != null) ? placeTarget.position : Vector3.zero;

            ResolveTargets(pickPose, pickPos, pickObject,
                out float pYaw, out float pElbow, out float pRoll,
                out float pApproachH, out float pTaskH, out float pSlotH);

            ResolveTargets(placePose, placePos, placeTarget,
                out float dYaw, out float dElbow, out float dRoll,
                out float dApproachH, out float dTaskH, out float dSlotH);

            Debug.Log($"[AutoTeleop] Pick yaw={pYaw:F1}° elbow={pElbow:F1}° roll={pRoll:F1}° | Place yaw={dYaw:F1}° elbow={dElbow:F1}° roll={dRoll:F1}°");

            // ── 상태 0: Ready ──
            SetState(0, "Ready");
            SetAllTargets(0f, 0f, 0f, 0f, 0f, false);
            yield return new WaitForSeconds(1f);

            // ── 상태 1: Approach_Pick ──
            SetState(1, "Approach_Pick");
            SetAllTargets(pYaw, pElbow, pRoll, pApproachH, pSlotH, false);
            yield return WaitUntilArrived();

            // ── 상태 2: Lower_Pick ──
            SetState(2, "Lower_Pick");
            targetArmCarriage = pTaskH;
            yield return WaitUntilArrived();
            yield return new WaitForSeconds(1f);

            // ── 상태 3: Grip ──
            SetState(3, "Grip");
            targetGripClosed = true;
            yield return new WaitForSeconds(0.5f);
            StickyAttach(); // 물체를 그리퍼에 부착 (100% 낙하 방지)
            yield return new WaitForSeconds(0.5f);

            // ── 상태 4: Lift_Pick ──
            SetState(4, "Lift_Pick");
            targetArmCarriage = pApproachH;
            yield return WaitUntilArrived();

            // ── 상태 5: Approach_Place ──
            SetState(5, "Approach_Place");
            SetAllTargets(dYaw, dElbow, dRoll, dApproachH, dSlotH, true);
            yield return WaitUntilArrived();

            // ── 상태 6: Lower_Place ──
            SetState(6, "Lower_Place");
            targetArmCarriage = dTaskH;
            yield return WaitUntilArrived();

            // ── 상태 7: Release ──
            SetState(7, "Release");
            StickyDetach(); // 부착 해제 → 자연 낙하
            targetGripClosed = false;
            yield return new WaitForSeconds(0f);

            // ── 상태 8: Lift_Place ──
            SetState(8, "Lift_Place");
            targetArmCarriage = dApproachH;
            yield return WaitUntilArrived();

            // ── 성공 판별 ──
            yield return new WaitForSeconds(0.5f); // 물체 낙하 안정 대기
            bool success = CheckPlaceSuccess();

            // ── 상태 9: Done ──
            SetState(9, success ? "Done_SUCCESS" : "Done_FAIL");
            isRunning = false;
            lastEpisodeSuccess = success;
            Debug.Log($"[AutoTeleop] ═══ Episode {episodeCount} {(success ? "✓ SUCCESS" : "✗ FAIL")} ═══");
        }

        // ================================================================
        //  Helpers
        // ================================================================

        void SetState(int index, string name)
        {
            currentStateIndex = index;
            currentState = $"{index}: {name}";
            Debug.Log($"[AutoTeleop] ──── State {index}: {name} ────");
        }

        void SetAllTargets(float yaw, float elbow, float roll,
                           float armH, float slotH, bool grip)
        {
            targetArmYaw       = yaw;
            targetArmElbow     = elbow;
            targetWristRoll    = roll;
            targetArmCarriage  = armH;
            targetSlotCarriage = slotH;
            targetGripClosed   = grip;
        }

        IEnumerator WaitUntilArrived()
        {
            while (!HasArrived())
                yield return null;
        }

        bool HasArrived()
        {
            return Mathf.Abs(armYaw       - targetArmYaw)       < revoluteThreshold
                && Mathf.Abs(armElbow     - targetArmElbow)     < revoluteThreshold
                && Mathf.Abs(wristRoll    - targetWristRoll)    < revoluteThreshold
                && Mathf.Abs(armCarriage  - targetArmCarriage)  < prismaticThreshold
                && Mathf.Abs(slotCarriage - targetSlotCarriage) < prismaticThreshold;
        }

        // ================================================================
        //  ROS2 Publish
        // ================================================================

        void Publish()
        {
            msg.position[0] = slotCarriage;
            msg.position[1] = armCarriage;

            msg.position[2] = armYaw       * Mathf.Deg2Rad;
            msg.position[3] = armElbow     * Mathf.Deg2Rad;
            msg.position[4] = wristRoll    * Mathf.Deg2Rad;
            msg.position[5] = gripperRight * Mathf.Deg2Rad;
            msg.position[6] = gripperLeft  * Mathf.Deg2Rad;

            msg.position[7] = -gripperRight * Mathf.Deg2Rad;
            msg.position[8] = -gripperLeft  * Mathf.Deg2Rad;

            ros.Publish(topicName, msg);
        }
    }
}
