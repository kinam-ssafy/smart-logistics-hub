// ============================================================================
// LogisticsTaskSequencer.cs
// Rule-based 물류 로봇 Step 5~12 시퀀서
// ArticulationBody 직접 제어 (ROS2 안 거침), Coroutine 상태머신
// ============================================================================
using System.Collections;
using System.Collections.Generic;
using UnityEngine;

namespace GiraffeBot.ROS2
{
    public class LogisticsTaskSequencer : MonoBehaviour
    {
        // ━━━━━━━━━━━━━━━━━━━ Inspector: 참조 ━━━━━━━━━━━━━━━━━━━
        [Header("References")]
        [Tooltip("RobotToteGripper (vac_grip_left에 붙어 있음)")]
        public RobotToteGripper toteGripper;
        [Tooltip("놓을 위치")]
        public Transform placeTarget;
        [Tooltip("로봇 베이스 (좌표 기준점)")]
        public Transform robotBase;
        [Tooltip("arm_yaw 조인트 Transform (IK 피벗)")]
        public Transform armYawJoint;

        // ━━━━━━━━━━━━━━━━━━━ Inspector: Drive ━━━━━━━━━━━━━━━━━━━
        [Header("Drive")]
        public float stiffness = 1000000f;
        public float damping   = 100000f;

        // ━━━━━━━━━━━━━━━━━━━ Inspector: 보간 속도 ━━━━━━━━━━━━━━━━━━━
        [Header("Speed — Revolute (deg/s)")]
        public float armYawSpeed    = 45f;
        public float armElbowSpeed  = 45f;
        public float wristRollSpeed = 60f;
        public float gripperSpeed   = 90f;
        public float scannerSpeed   = 60f;

        [Header("Speed — Prismatic (m/s)")]
        public float slotCarriageSpeed = 0.5f;
        public float armCarriageSpeed  = 0.5f;
        public float slideSpeed        = 0.5f;

        // ━━━━━━━━━━━━━━━━━━━ Inspector: 관절 한계 ━━━━━━━━━━━━━━━━━━━
        [Header("Limits — Revolute (degrees)")]
        public float armYawMin    = -120f;
        public float armYawMax    = 120f;
        public float armElbowMin  = -180f;
        public float armElbowMax  = 180f;
        public float wristRollMin = -180f;
        public float wristRollMax = 180f;
        public float gripperMax   = 120f;

        [Header("Limits — Prismatic (meters)")]
        public float slotCarriageMax = 4.5f;
        public float armCarriageMax  = 5.0f;
        public float slideMax        = 1.40f;

        // ━━━━━━━━━━━━━━━━━━━ Inspector: 시퀀스 파라미터 ━━━━━━━━━━━━━━━━━━━
        [Header("Tier")]
        [Tooltip("element 0 = 1층. 각 층 선반바닥의 월드 Y좌표")]
        public float[] tierHeights = { 0.675f, 1.593f, 2.5f, 3.5f, 4.4f };
        [Tooltip("slot_carriage=0일 때의 월드 Y좌표")]
        public float slotCarriageWorldOffset = 0.564f;
        [Tooltip("현재 작업 티어 인덱스")]
        public int targetTier = 0;

        [Header("Slide")]
        public float slideExtensionLeft = 1.2f;

        [Header("Scanner")]
        public float scannerYawTarget  = 90f;
        public float scannerArm2Target = -90f;

        [Header("Pick & Place Heights (slot 기준 상대값 m)")]
        [Tooltip("토트 위 안전 접근 높이")]
        public float approachHeight = 1.5f;
        [Tooltip("물체 자동 높이 계산 시 여유 오프셋 (양수=더 내려감)")]
        public float pickHeightOffset = 0.05f;
        [Tooltip("놓을 높이")]
        public float placeTaskHeight = 0.5f;

        [Header("SCARA IK")]
        public float linkLength1 = 0.926f;
        public float linkLength2 = 0.490f;

        [Header("Wrist Roll")]
        public bool  autoAlignWristRoll   = true;
        public float graspSymmetryDeg     = 90f;
        public float wristRollMountOffset = 0f;

        [Header("Gripper")]
        [Tooltip("그리퍼 최대 벌림 시 실제 폭 (m)")]
        public float gripperFullOpenWidth = 0.20f;
        [Tooltip("물체 대비 벌림 여유 배수")]
        public float gripperOpenMultiplier = 1.5f;
        [Tooltip("최소 그리퍼 벌림 각도 (도)")]
        public float gripperMinOpenAngle = 15f;
        [Tooltip("기준 물체 너비 (m) — 이 너비일 때 기준 닫힘 각도 적용")]
        public float referenceGripWidth = 0.05f;
        [Tooltip("기준 닫힘 각도 (도)")]
        public float referenceCloseAngle = 9f;

        // ━━━━━━━━━━━━━━━━━━━ Inspector: 제어 ━━━━━━━━━━━━━━━━━━━
        [Header("Control")]
        public bool autoStartOnPlay = false;
        [Tooltip("Inspector에서 체크하면 시퀀스 시작")]
        public bool triggerStart = false;
        public float revoluteThreshold  = 0.5f;
        public float prismaticThreshold = 0.01f;

        // ━━━━━━━━━━━━━━━━━━━ Inspector: 상태 모니터 ━━━━━━━━━━━━━━━━━━━
        [Header("Status (Read-Only)")]
        [SerializeField] string currentState = "Idle";
        [SerializeField] bool isRunning;

        // ━━━━━━━━━━━━━━━━━━━ 내부 상태 ━━━━━━━━━━━━━━━━━━━
        Transform grabbedTote;
        Vector3 toteFollowOffset;
        Transform pickObject; // 자동 선택된 pick 타겟

        Camera camScanner, camGripper;
        ROS2CameraPublisher pubScanner, pubGripper;

        // ArticulationBody 참조
        ArticulationBody abSlotCarriage, abArmCarriage;
        ArticulationBody abToteSlideLeft, abToteSlideRight;
        ArticulationBody abArmYaw, abArmElbow, abWristRoll;
        ArticulationBody abGripperRight, abGripperLeft;
        ArticulationBody abGripperRight2, abGripperLeft2;
        ArticulationBody abScannerYaw, abScannerArm2;

        // 현재/목표 관절값 — Prismatic (meters)
        float curSlotCarriage, tgtSlotCarriage;
        float curArmCarriage,  tgtArmCarriage;
        float curSlideLeft,    tgtSlideLeft;
        float curSlideRight,   tgtSlideRight;
        // 현재/목표 관절값 — Revolute (degrees)
        float curArmYaw,     tgtArmYaw;
        float curArmElbow,   tgtArmElbow;
        float curWristRoll,  tgtWristRoll;
        float curGripperR,   tgtGripperR;
        float curGripperL,   tgtGripperL;
        float curScannerYaw, tgtScannerYaw;
        float curScannerArm2,tgtScannerArm2;

        // 런타임 계산 그리퍼 각도
        float gripperOpenAngle;
        float gripperCloseAngle;

        bool ready;

        // ================================================================
        //  Lifecycle
        // ================================================================

        void Start()
        {
            DisableOtherControllers();
            FindArticulationBodies();
            if (!ready) return;

            SetupDrives();
            FindAndDisableCameras();

            if (autoStartOnPlay)
                StartCoroutine(RunSequence());
        }

        void Update()
        {
            if (triggerStart)
            {
                triggerStart = false;
                if (!isRunning)
                    StartCoroutine(RunSequence());
            }
        }

        void FixedUpdate()
        {
            if (!ready) return;

            // 토트 추적: 부모-자식 없이 직접 position 갱신
            if (grabbedTote != null && toteGripper != null && toteGripper.mountPoint != null)
                grabbedTote.position = toteGripper.mountPoint.position + toteFollowOffset;

            float dt = Time.fixedDeltaTime;

            // Prismatic 보간
            curSlotCarriage = Mathf.MoveTowards(curSlotCarriage, tgtSlotCarriage, slotCarriageSpeed * dt);
            curArmCarriage  = Mathf.MoveTowards(curArmCarriage,  tgtArmCarriage,  armCarriageSpeed * dt);
            curSlideLeft    = Mathf.MoveTowards(curSlideLeft,    tgtSlideLeft,    slideSpeed * dt);
            curSlideRight   = Mathf.MoveTowards(curSlideRight,   tgtSlideRight,   slideSpeed * dt);

            // Revolute 보간
            curArmYaw      = Mathf.MoveTowards(curArmYaw,      tgtArmYaw,      armYawSpeed * dt);
            curArmElbow    = Mathf.MoveTowards(curArmElbow,    tgtArmElbow,    armElbowSpeed * dt);
            curWristRoll   = Mathf.MoveTowards(curWristRoll,   tgtWristRoll,   wristRollSpeed * dt);
            curGripperR    = Mathf.MoveTowards(curGripperR,    tgtGripperR,    gripperSpeed * dt);
            curGripperL    = Mathf.MoveTowards(curGripperL,    tgtGripperL,    gripperSpeed * dt);
            curScannerYaw  = Mathf.MoveTowards(curScannerYaw,  tgtScannerYaw,  scannerSpeed * dt);
            curScannerArm2 = Mathf.MoveTowards(curScannerArm2, tgtScannerArm2, scannerSpeed * dt);

            // Clamp
            curSlotCarriage = Mathf.Clamp(curSlotCarriage, 0f, slotCarriageMax);
            curArmCarriage  = Mathf.Clamp(curArmCarriage, -1f, armCarriageMax);
            curSlideLeft    = Mathf.Clamp(curSlideLeft,    0f, slideMax);
            curSlideRight   = Mathf.Clamp(curSlideRight,   0f, slideMax);
            curArmYaw       = Mathf.Clamp(curArmYaw,      armYawMin,    armYawMax);
            curArmElbow     = Mathf.Clamp(curArmElbow,    armElbowMin,  armElbowMax);
            curWristRoll    = Mathf.Clamp(curWristRoll,   wristRollMin, wristRollMax);

            // xDrive 적용
            SetDriveTarget(abSlotCarriage,   curSlotCarriage);
            SetDriveTarget(abArmCarriage,    curArmCarriage);
            SetDriveTarget(abToteSlideLeft,  curSlideLeft);
            SetDriveTarget(abToteSlideRight, curSlideRight);
            SetDriveTarget(abArmYaw,         curArmYaw);
            SetDriveTarget(abArmElbow,       curArmElbow);
            SetDriveTarget(abWristRoll,      curWristRoll);
            SetDriveTarget(abGripperRight,   curGripperR);
            SetDriveTarget(abGripperLeft,    curGripperL);
            SetDriveTarget(abGripperRight2, -curGripperR);
            SetDriveTarget(abGripperLeft2,  -curGripperL);
            SetDriveTarget(abScannerYaw,     curScannerYaw);
            SetDriveTarget(abScannerArm2,    curScannerArm2);
        }

        // ================================================================
        //  상태머신 (Step 5 ~ 12)
        // ================================================================

        [ContextMenu("Start Sequence")]
        public void TriggerStart()
        {
            if (!isRunning)
                StartCoroutine(RunSequence());
        }

        IEnumerator RunSequence()
        {
            if (!ready) { Debug.LogError("[Seq] Not ready!"); yield break; }
            DisableOtherControllers();
            isRunning = true;

            float tierWorldY = (targetTier >= 0 && targetTier < tierHeights.Length)
                ? tierHeights[targetTier] : 0f;
            float tierTarget = Mathf.Max(0f, tierWorldY - slotCarriageWorldOffset);

            Debug.Log($"[Seq] ═══ Start (Tier {targetTier}, worldY={tierWorldY:F3}, slot={tierTarget:F3}) ═══");

            // ── Step 5: 슬롯 + 팔 동시 이동 ──
            SetState("Step5_LiftToTier");
            tgtSlotCarriage = tierTarget;
            tgtArmCarriage  = approachHeight;
            yield return WaitUntilArrived();

            // ── Step 7: 슬라이드 확장 → 토트 흡입 → 복귀 ──
            SetState("Step7_ExtendSlide");
            tgtSlideLeft = slideExtensionLeft;
            yield return WaitUntilArrived();

            SetState("Step7_GripTote");
            yield return new WaitForFixedUpdate();
            yield return new WaitForFixedUpdate();
            if (toteGripper != null)
            {
                bool gripped = toteGripper.GripTote();
                Debug.Log($"[Seq] GripTote → {gripped}");
                if (gripped && toteGripper.HeldTote != null)
                {
                    var tote = toteGripper.HeldTote.transform;
                    toteFollowOffset = tote.position - toteGripper.mountPoint.position;
                    grabbedTote = tote;
                    RestoreGripperItemCollision(tote);
                }
                else if (!gripped)
                    Debug.LogWarning("[Seq] GripTote 실패!");
            }
            yield return new WaitForSeconds(0.3f);

            SetState("Step8_RetractSlide");
            tgtSlideLeft = 0f;
            yield return WaitUntilArrived();

            // ── Step 9: 스캐너 ──
            if (abScannerYaw != null && abScannerArm2 != null)
            {
                SetState("Step9_Scanner");
                SetCamera(camScanner, pubScanner, true);
                tgtScannerYaw  = scannerYawTarget;
                tgtScannerArm2 = scannerArm2Target;
                yield return WaitUntilArrived();
                yield return new WaitForSeconds(0.5f);

                SetCamera(camScanner, pubScanner, false);
                tgtScannerYaw  = 0f;
                tgtScannerArm2 = 0f;
                yield return WaitUntilArrived();
            }

            // ── Step 10: 아이템 자동 선택 ──
            SetState("Step10_SelectItem");
            SetCamera(camGripper, pubGripper, true);

            if (grabbedTote != null)
                pickObject = AutoSelectPickObject(grabbedTote);

            if (pickObject != null)
            {
                Vector3 pickPos = pickObject.position;
                Debug.Log($"[Seq] Pick: '{pickObject.name}' at {pickPos}");

                // 그리퍼 각도 자동 계산
                ComputeGripperAngles(pickObject.gameObject);

                // IK
                float pickYaw = 0f, pickElbow = 0f, pickRoll = 0f;
                if (robotBase != null)
                {
                    SolveSCARA_IK(pickPos, out pickYaw, out pickElbow);
                    if (autoAlignWristRoll)
                        pickRoll = CalculateWristRoll(pickYaw, pickElbow, pickObject);
                }

                // 물체 Y → arm_carriage 자동 계산
                float pickTaskH = WorldYToArmCarriage(pickPos.y);
                Debug.Log($"[Seq] arm: approach={approachHeight:F3}, task={pickTaskH:F3} (auto)");

                // ── Step 11: 접근 → 하강 → 그립 → 리프트 ──
                SetState("Step11_Approach");
                tgtArmYaw      = pickYaw;
                tgtArmElbow    = pickElbow;
                tgtWristRoll   = pickRoll;
                tgtArmCarriage = approachHeight;
                tgtGripperR    = gripperOpenAngle;
                tgtGripperL    = -gripperOpenAngle;
                yield return WaitUntilArrived();

                SetState("Step11_Lower");
                tgtArmCarriage = pickTaskH;
                yield return WaitUntilArrived();
                yield return new WaitForSeconds(0.3f);

                SetState("Step11_Grip");
                tgtGripperR = gripperCloseAngle;
                tgtGripperL = -gripperCloseAngle;
                yield return new WaitForSeconds(1f);

                // 물체를 토트에서 분리
                if (pickObject.parent != null)
                {
                    pickObject.SetParent(null, worldPositionStays: true);
                    RestoreItemRobotCollision(pickObject);
                }

                SetState("Step11_Lift");
                tgtArmCarriage = approachHeight;
                yield return WaitUntilArrived();

                // ── Step 12: Place ──
                float placeYaw = 0f, placeElbow = 0f, placeRoll = 0f;
                Vector3 placePos = (placeTarget != null) ? placeTarget.position : Vector3.zero;

                if (robotBase != null && placeTarget != null)
                {
                    SolveSCARA_IK(placePos, out placeYaw, out placeElbow);
                    if (autoAlignWristRoll)
                        placeRoll = CalculateWristRoll(placeYaw, placeElbow, placeTarget);
                }

                SetState("Step12_ToPlace");
                tgtArmYaw      = placeYaw;
                tgtArmElbow    = placeElbow;
                tgtWristRoll   = placeRoll;
                tgtArmCarriage = approachHeight;
                yield return WaitUntilArrived();

                SetState("Step12_Lower");
                tgtArmCarriage = placeTaskHeight;
                yield return WaitUntilArrived();

                SetState("Step12_Release");
                tgtGripperR = gripperOpenAngle;
                tgtGripperL = -gripperOpenAngle;
                yield return new WaitForSeconds(1f);

                SetState("Step12_Lift");
                tgtArmCarriage = approachHeight;
                yield return WaitUntilArrived();

                pickObject = null;
            }
            else
            {
                Debug.LogWarning("[Seq] No pick target found, skipping pick & place");
            }

            // ── 토트 반납 ──
            SetCamera(camGripper, pubGripper, false);

            SetState("ArmHome");
            tgtArmYaw    = 0f;
            tgtArmElbow  = 0f;
            tgtWristRoll = 0f;
            tgtGripperR  = 0f;
            tgtGripperL  = 0f;
            yield return WaitUntilArrived();

            SetState("PushToteBack");
            tgtSlideLeft = slideExtensionLeft;
            yield return WaitUntilArrived();

            SetState("ReleaseTote");
            grabbedTote = null;
            if (toteGripper != null)
            {
                bool returned = toteGripper.ReturnTote();
                Debug.Log($"[Seq] ReturnTote → {returned}");
            }
            yield return new WaitForSeconds(0.3f);

            SetState("RetractSlide");
            tgtSlideLeft = 0f;
            yield return WaitUntilArrived();

            // ── 홈 복귀 ──
            SetState("ReturnHome");
            tgtSlotCarriage = 0f;
            tgtArmCarriage  = 0f;
            tgtSlideLeft    = 0f;
            tgtSlideRight   = 0f;
            tgtArmYaw       = 0f;
            tgtArmElbow     = 0f;
            tgtWristRoll    = 0f;
            tgtGripperR     = 0f;
            tgtGripperL     = 0f;
            tgtScannerYaw   = 0f;
            tgtScannerArm2  = 0f;
            yield return WaitUntilArrived();

            SetState("Complete");
            isRunning = false;
            Debug.Log("[Seq] ═══ Complete ═══");
        }

        // ================================================================
        //  물체 자동 선택
        // ================================================================

        Transform AutoSelectPickObject(Transform tote)
        {
            Transform itemsGroup = tote.Find("Items_Group");
            if (itemsGroup == null)
            {
                Debug.LogWarning("[Seq] Items_Group not found");
                return null;
            }

            Bounds toteBounds = GetCompositeBounds(tote.gameObject);
            Vector3 toteCenter = toteBounds.center;
            float toteRadius = Mathf.Max(toteBounds.extents.x, toteBounds.extents.z, 0.01f);

            Transform best = null;
            float bestScore = float.MinValue;

            for (int i = 0; i < itemsGroup.childCount; i++)
            {
                Transform child = itemsGroup.GetChild(i);
                if (!child.gameObject.activeInHierarchy) continue;

                Renderer rend = child.GetComponentInChildren<Renderer>();
                if (rend == null) continue;

                Vector3 pos = rend.bounds.center;

                float heightScore = pos.y;
                float distXZ = Vector2.Distance(
                    new Vector2(pos.x, pos.z),
                    new Vector2(toteCenter.x, toteCenter.z));
                float centerScore = 1f - Mathf.Clamp01(distXZ / toteRadius);

                // 위에 다른 물체가 있으면 감점
                float clearScore = Physics.Raycast(pos + Vector3.up * 0.01f, Vector3.up, 0.3f) ? 0f : 1f;

                float score = heightScore * 2f + centerScore * 1f + clearScore * 3f;

                Debug.Log($"[Seq] Item '{child.name}': h={pos.y:F3}, dist={distXZ:F3}, clear={clearScore}, score={score:F2}");

                if (score > bestScore)
                {
                    bestScore = score;
                    best = child;
                }
            }

            if (best != null)
                Debug.Log($"[Seq] ★ Selected: '{best.name}' (score={bestScore:F2})");
            else
                Debug.LogWarning("[Seq] No active items in tote");

            return best;
        }

        // ================================================================
        //  높이 변환
        // ================================================================

        float WorldYToArmCarriage(float objectWorldY)
        {
            float slotWorldY = slotCarriageWorldOffset + tgtSlotCarriage;
            return Mathf.Max(0f, objectWorldY - slotWorldY + pickHeightOffset);
        }

        // ================================================================
        //  그리퍼 각도 자동 계산
        // ================================================================

        void ComputeGripperAngles(GameObject obj)
        {
            float objWidth = MeasureObjectWidth(obj);
            float fraction = objWidth / Mathf.Max(gripperFullOpenWidth, 0.01f);

            gripperOpenAngle = Mathf.Clamp(
                fraction * gripperMax * gripperOpenMultiplier,
                gripperMinOpenAngle, gripperMax);

            gripperCloseAngle = Mathf.Clamp(
                referenceCloseAngle * (objWidth / Mathf.Max(referenceGripWidth, 0.001f)),
                2f, gripperOpenAngle - 5f);

            Debug.Log($"[Seq] Gripper: width={objWidth:F3}m → open={gripperOpenAngle:F1}° close={gripperCloseAngle:F1}°");
        }

        float MeasureObjectWidth(GameObject obj)
        {
            Physics.SyncTransforms();
            Collider[] cols = obj.GetComponentsInChildren<Collider>();
            if (cols.Length == 0) return gripperFullOpenWidth;

            Bounds combined = cols[0].bounds;
            for (int i = 1; i < cols.Length; i++)
                combined.Encapsulate(cols[i].bounds);

            float widthX = ProbeAxisWidth(combined.center, Vector3.right, combined.extents.magnitude + 0.1f, obj);
            float widthZ = ProbeAxisWidth(combined.center, Vector3.forward, combined.extents.magnitude + 0.1f, obj);

            float width;
            if (widthX > 0f && widthZ > 0f) width = Mathf.Min(widthX, widthZ);
            else if (widthX > 0f) width = widthX;
            else if (widthZ > 0f) width = widthZ;
            else width = Mathf.Min(combined.size.x, combined.size.z);

            return Mathf.Max(width, 0.01f);
        }

        float ProbeAxisWidth(Vector3 center, Vector3 axis, float range, GameObject target)
        {
            float d1 = FindTargetHitDist(center - axis * range, axis, range * 2f, target);
            float d2 = FindTargetHitDist(center + axis * range, -axis, range * 2f, target);
            if (d1 >= 0f && d2 >= 0f) return (range * 2f) - d1 - d2;
            return -1f;
        }

        float FindTargetHitDist(Vector3 origin, Vector3 dir, float maxDist, GameObject target)
        {
            RaycastHit[] hits = Physics.RaycastAll(origin, dir, maxDist);
            float closest = -1f;
            foreach (var hit in hits)
            {
                if (hit.transform == target.transform || hit.transform.IsChildOf(target.transform))
                    if (closest < 0f || hit.distance < closest) closest = hit.distance;
            }
            return closest;
        }

        // ================================================================
        //  SCARA 2D IK
        // ================================================================

        bool SolveSCARA_IK(Vector3 targetPos, out float yaw, out float elbow)
        {
            yaw = 0f; elbow = 0f;
            if (robotBase == null) return false;

            Vector3 pivotWorld = (armYawJoint != null) ? armYawJoint.position : robotBase.position;
            Vector3 localTarget = robotBase.InverseTransformPoint(targetPos);
            Vector3 localPivot  = robotBase.InverseTransformPoint(pivotWorld);

            float tx = localTarget.x - localPivot.x;
            float tz = localTarget.z - localPivot.z;
            float D  = Mathf.Sqrt(tx * tx + tz * tz);

            float Dmax = linkLength1 + linkLength2;
            float Dmin = Mathf.Abs(linkLength1 - linkLength2);
            if (D > Dmax) { D = Dmax - 0.001f; Debug.LogWarning($"[Seq] IK: out of reach ({D:F3}>{Dmax:F3})"); }
            else if (D < Dmin) { D = Dmin + 0.001f; }

            float cosTheta2 = (linkLength1 * linkLength1 + linkLength2 * linkLength2 - D * D)
                             / (2f * linkLength1 * linkLength2);
            cosTheta2 = Mathf.Clamp(cosTheta2, -1f, 1f);

            float theta2Neg = -Mathf.Acos(cosTheta2);
            float theta2Pos =  Mathf.Acos(cosTheta2);
            float phi = Mathf.Atan2(tx, tz);

            float betaNeg = Mathf.Atan2(linkLength2 * Mathf.Sin(theta2Neg), linkLength1 - linkLength2 * Mathf.Cos(theta2Neg));
            float yawNeg  = (phi + betaNeg) * Mathf.Rad2Deg;

            float betaPos = Mathf.Atan2(linkLength2 * Mathf.Sin(theta2Pos), linkLength1 - linkLength2 * Mathf.Cos(theta2Pos));
            float yawPos  = (phi + betaPos) * Mathf.Rad2Deg;

            if (Mathf.Abs(yawNeg) <= Mathf.Abs(yawPos))
            { yaw = yawNeg; elbow = theta2Neg * Mathf.Rad2Deg; }
            else
            { yaw = yawPos; elbow = theta2Pos * Mathf.Rad2Deg; }

            Debug.Log($"[Seq] IK: D={D:F3} → yaw={yaw:F1}° elbow={elbow:F1}°");
            return true;
        }

        // ================================================================
        //  Wrist Roll 자동 정렬
        // ================================================================

        float CalculateWristRoll(float armYawDeg, float armElbowDeg, Transform targetObj)
        {
            if (targetObj == null) return 0f;
            float armTotalYRot = armYawDeg + armElbowDeg;
            float objectYRot = targetObj.eulerAngles.y;
            if (robotBase != null) objectYRot -= robotBase.eulerAngles.y;
            float relative = objectYRot - armTotalYRot - wristRollMountOffset;
            relative = Mathf.Repeat(relative + 180f, 360f) - 180f;
            float sym = Mathf.Max(graspSymmetryDeg, 1f);
            return relative - Mathf.Round(relative / sym) * sym;
        }

        // ================================================================
        //  충돌 관리
        // ================================================================

        void RestoreGripperItemCollision(Transform tote)
        {
            Transform itemsGroup = tote.Find("Items_Group");
            if (itemsGroup == null) return;

            var itemCols = itemsGroup.GetComponentsInChildren<Collider>();
            var gripCols = new List<Collider>();
            if (abGripperRight  != null) gripCols.AddRange(abGripperRight.GetComponentsInChildren<Collider>());
            if (abGripperLeft   != null) gripCols.AddRange(abGripperLeft.GetComponentsInChildren<Collider>());
            if (abGripperRight2 != null) gripCols.AddRange(abGripperRight2.GetComponentsInChildren<Collider>());
            if (abGripperLeft2  != null) gripCols.AddRange(abGripperLeft2.GetComponentsInChildren<Collider>());

            foreach (var ic in itemCols)
                foreach (var gc in gripCols)
                    Physics.IgnoreCollision(ic, gc, false);
        }

        void RestoreItemRobotCollision(Transform item)
        {
            var itemCols = item.GetComponentsInChildren<Collider>();
            Transform root = (toteGripper != null) ? toteGripper.transform.root : transform.root;
            var robotCols = root.GetComponentsInChildren<Collider>();

            foreach (var ic in itemCols)
                foreach (var rc in robotCols)
                    Physics.IgnoreCollision(ic, rc, false);
        }

        // ================================================================
        //  AB 탐색 & Drive 설정
        // ================================================================

        void FindArticulationBodies()
        {
            Transform searchRoot = (robotBase != null) ? robotBase : transform;

            foreach (var ab in searchRoot.GetComponentsInChildren<ArticulationBody>())
            {
                string n = ab.gameObject.name.ToLower();

                if      (abSlotCarriage   == null && Match(n, "slot_carriage"))     abSlotCarriage   = ab;
                else if (abArmCarriage    == null && Match(n, "arm_carriage"))      abArmCarriage    = ab;
                else if (abToteSlideLeft  == null && Match(n, "tote_slide_left"))   abToteSlideLeft  = ab;
                else if (abToteSlideRight == null && Match(n, "tote_slide_right"))  abToteSlideRight = ab;
                else if (abArmYaw         == null && Match(n, "arm_yaw_base"))     abArmYaw         = ab;
                else if (abArmElbow       == null && (Match(n, "arm_elbow") || Match(n, "h_arm2")))  abArmElbow = ab;
                else if (abWristRoll      == null && Match(n, "wrist_roll"))        abWristRoll      = ab;
                else if (abGripperRight   == null && (Match(n, "gripper_right") || Match(n, "r1")))  abGripperRight  = ab;
                else if (abGripperLeft    == null && (Match(n, "gripper_left")  || Match(n, "l1")))  abGripperLeft   = ab;
                else if (abGripperRight2  == null && (Match(n, "gripper_right2")|| Match(n, "r2")))  abGripperRight2 = ab;
                else if (abGripperLeft2   == null && (Match(n, "gripper_left2") || Match(n, "l2")))  abGripperLeft2  = ab;
                else if (abScannerYaw     == null && (Match(n, "scanner_yaw") || n == "scanner_arm_yaw_base")) abScannerYaw = ab;
                else if (abScannerArm2    == null && (Match(n, "scanner_arm2") || n == "scanner_arm1"))        abScannerArm2 = ab;
            }

            bool ok = true;
            if (!abSlotCarriage)  { Debug.LogError("[Seq] slot_carriage not found!");  ok = false; }
            if (!abArmCarriage)   { Debug.LogError("[Seq] arm_carriage not found!");   ok = false; }
            if (!abToteSlideLeft) { Debug.LogError("[Seq] tote_slide_left not found!"); ok = false; }
            if (!abArmYaw)        { Debug.LogError("[Seq] arm_yaw_base not found!");   ok = false; }
            if (!abArmElbow)      { Debug.LogError("[Seq] arm_elbow not found!");      ok = false; }
            if (!abWristRoll)     { Debug.LogError("[Seq] wrist_roll not found!");     ok = false; }
            if (!abGripperRight)  { Debug.LogError("[Seq] gripper_right not found!");  ok = false; }
            if (!abGripperLeft)   { Debug.LogError("[Seq] gripper_left not found!");   ok = false; }

            ready = ok;
            if (ready) Debug.Log("[Seq] All required joints found.");
        }

        bool Match(string actual, string expected)
        {
            return actual == expected || actual == expected + "_pivot" || actual == expected + "_link";
        }

        void SetupDrives()
        {
            ConfigureDrive(abSlotCarriage,   0f, slotCarriageMax);
            ConfigureDrive(abArmCarriage,   -1f, armCarriageMax);
            ConfigureDrive(abToteSlideLeft,  0f, slideMax);
            ConfigureDrive(abToteSlideRight, 0f, slideMax);
            ConfigureDrive(abArmYaw,        armYawMin,    armYawMax);
            ConfigureDrive(abArmElbow,      armElbowMin,  armElbowMax);
            ConfigureDrive(abWristRoll,     wristRollMin, wristRollMax);
            ConfigureDrive(abGripperRight,  0f, gripperMax);
            ConfigureDrive(abGripperLeft,  -gripperMax, 0f);
            ConfigureDrive(abGripperRight2, -gripperMax, 0f);
            ConfigureDrive(abGripperLeft2,  0f, gripperMax);
            ConfigureDrive(abScannerYaw,   -180f, 180f);
            ConfigureDrive(abScannerArm2,  -180f, 180f);
        }

        void ConfigureDrive(ArticulationBody ab, float lo, float hi)
        {
            if (ab == null) return;
            var d = ab.xDrive;
            d.stiffness  = stiffness;
            d.damping    = damping;
            d.forceLimit = float.MaxValue;
            d.lowerLimit = lo;
            d.upperLimit = hi;
            d.target     = 0f;
            ab.xDrive    = d;
        }

        void SetDriveTarget(ArticulationBody ab, float value)
        {
            if (ab == null) return;
            var d = ab.xDrive;
            d.target  = value;
            ab.xDrive = d;
        }

        // ================================================================
        //  카메라 & 기타
        // ================================================================

        void FindAndDisableCameras()
        {
            foreach (var pub in FindObjectsOfType<ROS2CameraPublisher>(true))
            {
                string n = pub.gameObject.name;
                if (n.Contains("Scanner") || n.Contains("scanner"))
                { pubScanner = pub; camScanner = pub.GetComponent<Camera>(); }
                else if (n.Contains("Gripper") || n.Contains("gripper"))
                { pubGripper = pub; camGripper = pub.GetComponent<Camera>(); }
            }
            SetCamera(camScanner, pubScanner, false);
            SetCamera(camGripper, pubGripper, false);
        }

        void SetCamera(Camera cam, ROS2CameraPublisher pub, bool on)
        {
            if (cam != null) cam.enabled = on;
            if (pub != null) pub.enablePublishing = on;
        }

        Bounds GetCompositeBounds(GameObject obj)
        {
            Renderer[] renderers = obj.GetComponentsInChildren<Renderer>();
            if (renderers.Length == 0) return new Bounds(obj.transform.position, Vector3.one);
            Bounds b = renderers[0].bounds;
            for (int i = 1; i < renderers.Length; i++)
                b.Encapsulate(renderers[i].bounds);
            return b;
        }

        void SetState(string name)
        {
            currentState = name;
            Debug.Log($"[Seq] ── {name} ──");
        }

        IEnumerator WaitUntilArrived()
        {
            while (!HasArrived()) yield return null;
        }

        bool HasArrived()
        {
            return Mathf.Abs(curSlotCarriage - tgtSlotCarriage) < prismaticThreshold
                && Mathf.Abs(curArmCarriage  - tgtArmCarriage)  < prismaticThreshold
                && Mathf.Abs(curSlideLeft    - tgtSlideLeft)    < prismaticThreshold
                && Mathf.Abs(curSlideRight   - tgtSlideRight)   < prismaticThreshold
                && Mathf.Abs(curArmYaw       - tgtArmYaw)       < revoluteThreshold
                && Mathf.Abs(curArmElbow     - tgtArmElbow)     < revoluteThreshold
                && Mathf.Abs(curWristRoll    - tgtWristRoll)    < revoluteThreshold
                && Mathf.Abs(curGripperR     - tgtGripperR)     < revoluteThreshold
                && Mathf.Abs(curGripperL     - tgtGripperL)     < revoluteThreshold
                && Mathf.Abs(curScannerYaw   - tgtScannerYaw)   < revoluteThreshold
                && Mathf.Abs(curScannerArm2  - tgtScannerArm2)  < revoluteThreshold;
        }

        [ContextMenu("Disable Other Controllers")]
        public void DisableOtherControllers()
        {
            foreach (var rc in FindObjectsOfType<RobotController>())
            { rc.enabled = false; }
            foreach (var at in FindObjectsOfType<VLAAutoTeleop>())
            { at.StopAllCoroutines(); at.enabled = false; }
        }
    }
}
