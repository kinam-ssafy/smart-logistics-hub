using UnityEngine;
using Unity.Robotics.ROSTCPConnector;
using RosMessageTypes.Std;
using System.Collections.Generic;

namespace GiraffeBot.ROS2
{
    /// <summary>
    /// ROS2 토픽으로 토트 파지/해제 + 물체 위치 쿼리.
    /// /robot_01/tote_grip (std_msgs/String) 수신:
    ///   "grip"    → GripTote()
    ///   "release" → ReleaseTote()
    ///   "return"  → ReturnTote()
    /// /robot_01/tote_objects_query (std_msgs/String) 수신:
    ///   "query"   → 잡힌 토트 내 물체 월드좌표를 /robot_01/tote_objects로 응답
    /// </summary>
    public class ROS2ToteGripSubscriber : MonoBehaviour
    {
        [Header("ROS2")]
        public string topicName = "/robot_01/tote_grip";
        public string queryTopicName = "/robot_01/tote_objects_query";
        public string responseTopicName = "/robot_01/tote_objects";

        [Header("Reference")]
        public RobotToteGripper toteGripper;

        [Tooltip("SCARA arm pivot (arm_yaw 회전축). 비워두면 자동 탐색.")]
        public Transform armPivot;

        [Tooltip("아이템 접착 기준점 (wrist_roll 등). 비워두면 자동 탐색.")]
        public Transform gripperTip;

        ROSConnection ros;

        // ── TeleportRoot 물체 이탈 방지 ──
        TeleportItemCatcher itemCatcher;

        // ── 아이템 접착 상태 ──
        Transform attachedItem;
        Rigidbody attachedRb;
        bool attachedWasKinematic;
        Vector3 attachOffset;
        Quaternion attachRotOffset;
        Collider[] attachedItemColliders;

        // ── 직전 release 아이템 참조 (clear_gripper용) ──
        Collider[] lastReleasedItemColliders;

        // ── catch_placed 대기 중인 아이템 참조 ──
        Transform pendingCatchItem;

        void Start()
        {
            if (toteGripper == null)
                toteGripper = GetComponentInChildren<RobotToteGripper>();
            if (toteGripper == null)
                toteGripper = transform.root.GetComponentInChildren<RobotToteGripper>();

            // gripper tip 자동 탐색 (wrist_roll)
            if (gripperTip == null)
            {
                var allBodies = transform.root.GetComponentsInChildren<ArticulationBody>(true);
                foreach (var ab in allBodies)
                {
                    if (ab.name.Contains("wrist_roll"))
                    {
                        gripperTip = ab.transform;
                        Debug.Log($"[ToteGripSub] Auto-found gripper tip: {gripperTip.name}");
                        break;
                    }
                }
            }

            // arm pivot 자동 탐색 — 로봇 루트의 자식 전체에서 검색
            if (armPivot == null)
            {
                var allBodies = transform.root.GetComponentsInChildren<ArticulationBody>(true);

                foreach (var ab in allBodies)
                {
                    if (ab.name.Contains("arm_yaw"))
                    {
                        armPivot = ab.transform;
                        break;
                    }
                }
                if (armPivot != null)
                    Debug.Log($"[ToteGripSub] Auto-found arm pivot: {armPivot.name}" +
                              $" parent={armPivot.parent?.name ?? "null"}");
                else
                    Debug.LogWarning("[ToteGripSub] arm pivot not found!");
            }

            // TeleportRoot 물체 이탈 방지 — 로봇 루트에서 탐색
            itemCatcher = transform.root.GetComponentInChildren<TeleportItemCatcher>();
            if (itemCatcher != null)
                Debug.Log("[ToteGripSub] TeleportItemCatcher 연동 완료");

            ros = ROSConnection.GetOrCreateInstance();
            ros.Subscribe<StringMsg>(topicName, OnToteGripCommand);
            ros.Subscribe<StringMsg>(queryTopicName, OnToteObjectsQuery);
            ros.RegisterPublisher<StringMsg>(responseTopicName);

            Debug.Log($"[ToteGripSub] Subscribed to {topicName}, {queryTopicName}");
        }

        void OnToteGripCommand(StringMsg msg)
        {
            if (toteGripper == null)
            {
                Debug.LogWarning("[ToteGripSub] RobotToteGripper not found!");
                return;
            }

            string cmd = msg.data.Trim().ToLower();

            switch (cmd)
            {
                case "grip":
                    bool gripped = toteGripper.GripTote();
                    Debug.Log($"[ToteGripSub] GripTote → {gripped}");
                    break;
                case "release":
                    bool released = toteGripper.ReleaseTote();
                    Debug.Log($"[ToteGripSub] ReleaseTote → {released}");
                    break;
                case "return":
                    bool returned = toteGripper.ReturnTote();
                    Debug.Log($"[ToteGripSub] ReturnTote → {returned}");
                    break;
                case "attach_item":
                    AttachNearestItem();
                    break;
                case "release_item":
                    // 물체 참조를 저장 (catch_placed에서 사용)
                    pendingCatchItem = attachedItem;
                    ReleaseAttachedItem();
                    break;
                case "clear_gripper":
                    ClearGripperCollision();
                    break;
                case "catch_placed":
                    // RETURN_HOME 완료 후: 대기 중인 아이템을 즉시 로봇 자식으로 편입
                    if (itemCatcher != null && pendingCatchItem != null)
                    {
                        itemCatcher.CatchImmediate(pendingCatchItem);
                        Debug.Log($"[ToteGripSub] catch_placed → '{pendingCatchItem.name}' 편입");
                    }
                    pendingCatchItem = null;
                    break;
                case "release_caught":
                    // 반출 구역 도착 시: 캐치된 물체를 해제 + 삭제
                    if (itemCatcher != null)
                        itemCatcher.DestroyCaughtItems();
                    Debug.Log("[ToteGripSub] release_caught → 캐치 물체 삭제");
                    break;
                default:
                    Debug.LogWarning($"[ToteGripSub] Unknown command: '{cmd}'");
                    break;
            }
        }

        void OnToteObjectsQuery(StringMsg msg)
        {
            if (toteGripper == null || !toteGripper.IsHoldingTote)
            {
                PublishResponse("{\"objects\":[]}");
                Debug.LogWarning("[ToteGripSub] No tote held — empty response");
                return;
            }

            var heldTote = toteGripper.HeldTote;
            Transform itemsGroup = heldTote.transform.Find("Items_Group");
            if (itemsGroup == null)
            {
                PublishResponse("{\"objects\":[]}");
                Debug.LogWarning("[ToteGripSub] Items_Group not found in held tote");
                return;
            }

            Transform pivot = armPivot != null ? armPivot : transform.root;

            // arm_carriage (비회전 부모) 프레임의 right/forward 벡터
            Transform baseFrame = (armPivot != null && armPivot.parent != null)
                ? armPivot.parent : transform.root;

            Vector3 pivotPos = pivot.position;
            Vector3 bRight   = baseFrame.right;
            Vector3 bForward = baseFrame.forward;

            // ── 진단: 스케일 & 계층 ──
            Vector3 toteScale = heldTote.transform.lossyScale;
            Vector3 totePos = heldTote.transform.position;
            Debug.Log($"[ToteGripSub] pivot={pivot.name} pos={pivotPos}" +
                      $" base={baseFrame.name} right={bRight} fwd={bForward}");
            Debug.Log($"[ToteGripSub] tote={heldTote.name} pos={totePos}" +
                      $" lossyScale={toteScale}" +
                      $" igLocal={itemsGroup.localPosition}" +
                      $" igWorld={itemsGroup.position}");

            // 피벗→토트 방향 검증
            Vector3 toTote = totePos - pivotPos;
            float toToteFwd = Vector3.Dot(toTote, bForward);
            float toToteRight = Vector3.Dot(toTote, bRight);
            Debug.Log($"[ToteGripSub] pivot→tote: dist={toTote.magnitude:F3}m" +
                      $" fwdProj={toToteFwd:F3} rightProj={toToteRight:F3}" +
                      $" (IK에서: z={toToteFwd:F3} x={toToteRight:F3})");

            var ci = System.Globalization.CultureInfo.InvariantCulture;

            string header =
                "\"px\":" + pivotPos.x.ToString("F4", ci) + "," +
                "\"py\":" + pivotPos.y.ToString("F4", ci) + "," +
                "\"pz\":" + pivotPos.z.ToString("F4", ci) + "," +
                "\"rx\":" + bRight.x.ToString("F4", ci) + "," +
                "\"ry\":" + bRight.y.ToString("F4", ci) + "," +
                "\"rz\":" + bRight.z.ToString("F4", ci) + "," +
                "\"fx\":" + bForward.x.ToString("F4", ci) + "," +
                "\"fy\":" + bForward.y.ToString("F4", ci) + "," +
                "\"fz\":" + bForward.z.ToString("F4", ci);

            // ── 아이템 위치 계산 ──
            // Items_Group.position을 기준점으로 사용 (TransformPoint 대신 — scale 50 문제 회피)
            // Items_Group은 Rigidbody 없는 순수 Transform → 부모(토트) 이동 시 자동 갱신됨
            Vector3 igWorldPos = itemsGroup.position;

            var activeChildren = new List<Transform>();
            Vector3 rawCentroid = Vector3.zero;
            foreach (Transform child in itemsGroup)
            {
                if (!child.gameObject.activeInHierarchy) continue;
                activeChildren.Add(child);
                rawCentroid += child.position;
            }

            Vector3 correction = Vector3.zero;
            if (activeChildren.Count > 0)
            {
                rawCentroid /= activeChildren.Count;
                // Items_Group.position = 토트 hierarchy에서 정확히 계산된 월드 위치
                // rawCentroid = 아이템 Rigidbody들의 실제 위치 (stale 가능)
                correction = igWorldPos - rawCentroid;
                float corrDist = correction.magnitude;

                Debug.Log($"[ToteGripSub] igWorldPos={igWorldPos}" +
                          $" rawCentroid={rawCentroid}" +
                          $" correction={corrDist:F3}m");

                if (corrDist > 0.01f)
                    Debug.LogWarning($"[ToteGripSub] Items stale!" +
                                    $" correction={corrDist:F2}m" +
                                    $" igWorld={igWorldPos} raw={rawCentroid}");
            }

            var entries = new List<string>();

            foreach (var child in activeChildren)
            {
                Renderer rend = child.GetComponentInChildren<Renderer>();
                Vector3 size = rend != null ? rend.bounds.size : Vector3.one * 0.05f;
                // bounds.center = 실제 시각적 중심 (transform.position은 모델 pivot이라 오차 발생)
                Vector3 wp = rend != null ? rend.bounds.center : child.position + correction;

                // 진단: 이 아이템의 피벗 기준 IK 좌표
                Vector3 d = wp - pivotPos;
                float ikZ = Vector3.Dot(d, bForward);
                float ikX = Vector3.Dot(d, bRight);
                float ikD = Mathf.Sqrt(ikX * ikX + ikZ * ikZ);

                var rb = child.GetComponent<Rigidbody>();
                string rbInfo = rb != null
                    ? $"rb={(!rb.isKinematic ? "dynamic" : "kinematic")}"
                    : "noRb";

                string safeName = child.name
                    .Replace("\\", "")
                    .Replace("\"", "'")
                    .Replace("\n", " ")
                    .Replace("\r", "");

                Debug.Log($"[ToteGripSub] {safeName}: raw={child.position}" +
                          $" corrected={wp} IK(x={ikX:F3},z={ikZ:F3},D={ikD:F3}) {rbInfo}");

                string entry = "{" +
                    "\"name\":\"" + safeName + "\"," +
                    "\"wx\":" + wp.x.ToString("F4", ci) + "," +
                    "\"wy\":" + wp.y.ToString("F4", ci) + "," +
                    "\"wz\":" + wp.z.ToString("F4", ci) + "," +
                    "\"width\":" + size.x.ToString("F4", ci) + "," +
                    "\"height\":" + size.y.ToString("F4", ci) + "," +
                    "\"depth\":" + size.z.ToString("F4", ci) +
                    "}";
                entries.Add(entry);
            }

            string json = "{" + header + ",\"objects\":[" +
                          string.Join(",", entries) + "]}";
            PublishResponse(json);
            Debug.Log($"[ToteGripSub] Response: {entries.Count} objects");
        }

        // ── 아이템 접착 (Adhesion Grip) ──────────────────────────────

        void LateUpdate()
        {
            // 접착된 아이템 위치+회전 추적
            if (attachedItem == null) return;
            attachedItem.position = gripperTip.position + gripperTip.rotation * attachOffset;
            attachedItem.rotation = gripperTip.rotation * attachRotOffset;
        }

        void AttachNearestItem()
        {
            if (attachedItem != null)
            {
                Debug.Log("[ToteGripSub] Already holding an item");
                return;
            }

            if (gripperTip == null)
            {
                Debug.LogWarning("[ToteGripSub] gripperTip not set — cannot attach");
                return;
            }

            // 잡힌 토트의 Items_Group에서 가장 가까운 아이템 찾기
            Transform itemsGroup = null;
            if (toteGripper != null && toteGripper.IsHoldingTote)
            {
                itemsGroup = toteGripper.HeldTote.transform.Find("Items_Group");
            }

            if (itemsGroup == null)
            {
                Debug.LogWarning("[ToteGripSub] No Items_Group found");
                return;
            }

            Transform best = null;
            float bestDist = float.MaxValue;
            foreach (Transform child in itemsGroup)
            {
                if (!child.gameObject.activeInHierarchy) continue;
                float d = Vector3.Distance(gripperTip.position, child.position);
                if (d < bestDist)
                {
                    bestDist = d;
                    best = child;
                }
            }

            if (best == null)
            {
                Debug.LogWarning("[ToteGripSub] No active items to attach");
                return;
            }

            // 접착: kinematic으로 전환, 오프셋 저장
            attachedItem = best;
            attachedRb = best.GetComponent<Rigidbody>();
            if (attachedRb != null)
            {
                attachedWasKinematic = attachedRb.isKinematic;
                attachedRb.isKinematic = true;
            }
            attachOffset = Quaternion.Inverse(gripperTip.rotation) * (best.position - gripperTip.position);
            attachRotOffset = Quaternion.Inverse(gripperTip.rotation) * best.rotation;

            // 접착 중 아이템 콜라이더 비활성화 (모든 물리충돌 차단)
            attachedItemColliders = best.GetComponentsInChildren<Collider>();
            foreach (var col in attachedItemColliders)
                col.enabled = false;

            Debug.Log($"[ToteGripSub] ★ ATTACHED '{best.name}' " +
                      $"dist={bestDist:F3}m offset={attachOffset} " +
                      $"(disabled {attachedItemColliders.Length} colliders)");
        }

        void ReleaseAttachedItem()
        {
            if (attachedItem == null)
            {
                Debug.Log("[ToteGripSub] No item attached");
                return;
            }

            string itemName = attachedItem.name;

            // 콜라이더 다시 활성화
            if (attachedItemColliders != null)
            {
                foreach (var col in attachedItemColliders)
                    if (col != null) col.enabled = true;
            }

            // clear_gripper에서 사용할 참조 저장
            lastReleasedItemColliders = attachedItemColliders;
            attachedItemColliders = null;

            // 토트 계층에서 분리 → 월드 루트로 이동 (토트 반납 시 같이 안 움직이게)
            attachedItem.SetParent(null);

            // 원래 상태 복원
            if (attachedRb != null)
                attachedRb.isKinematic = attachedWasKinematic;

            attachedItem = null;
            attachedRb = null;

            Debug.Log($"[ToteGripSub] Released '{itemName}' (awaiting clear_gripper)");
        }

        void ClearGripperCollision()
        {
            if (lastReleasedItemColliders == null || gripperTip == null)
            {
                Debug.Log("[ToteGripSub] No released item to clear");
                return;
            }

            Collider[] gripperColliders = gripperTip.GetComponentsInChildren<Collider>();
            foreach (var itemCol in lastReleasedItemColliders)
            {
                if (itemCol == null) continue;
                foreach (var gripCol in gripperColliders)
                {
                    if (gripCol == null) continue;
                    Physics.IgnoreCollision(itemCol, gripCol, true);
                }
            }

            Debug.Log($"[ToteGripSub] Gripper↔item collision ignored");

            // 2초 후 충돌 복구
            StartCoroutine(RestoreCollision(lastReleasedItemColliders, gripperColliders));
            lastReleasedItemColliders = null;
        }

        System.Collections.IEnumerator RestoreCollision(
            Collider[] itemColliders, Collider[] gripColliders)
        {
            yield return new WaitForSeconds(2.0f);

            if (itemColliders == null || gripColliders == null) yield break;

            foreach (var itemCol in itemColliders)
            {
                if (itemCol == null) continue;
                foreach (var gripCol in gripColliders)
                {
                    if (gripCol == null) continue;
                    Physics.IgnoreCollision(itemCol, gripCol, false);
                }
            }
            Debug.Log("[ToteGripSub] Gripper collision restored");
        }

        void PublishResponse(string json)
        {
            var response = new StringMsg { data = json };
            ros.Publish(responseTopicName, response);
        }
    }
}
