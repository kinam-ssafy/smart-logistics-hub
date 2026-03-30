using UnityEngine;
using System.Collections;
using System.Collections.Generic;
using Unity.Robotics.ROSTCPConnector;
using RosMessageTypes.Std;

namespace GiraffeBot.ROS2
{
    /// <summary>
    /// ROS2 서비스 서버: task_pickup, task_dropoff, task_restock
    /// + 토트 내 물체 위치 쿼리: /{ns}/tote_objects 토픽 (String, JSON)
    ///
    /// Navigator(Python)에서 서비스 호출 → Unity에서 슬라이드/그리퍼 물리 동작 수행 → 결과 반환.
    /// ROSConnection.ImplementService를 사용하여 Unity가 서비스 서버 역할.
    ///
    /// Attach to: 로봇 루트 GameObject (GiraffeBotSensorManager와 같은 오브젝트)
    /// </summary>
    public class ROS2TaskService : MonoBehaviour
    {
        [Header("Robot Configuration")]
        public string robotNamespace = "robot_01";

        [Header("Tote Object Query")]
        [Tooltip("토트 내부 물체들의 부모 Transform (예: Tote_Items)")]
        public Transform toteItemsParent;
        [Tooltip("arm 피벗 (arm_yaw 관절의 ArticulationBody)")]
        public ArticulationBody armPivot;

        [Header("Slide Settings")]
        [Tooltip("슬라이드 확장 시 slot_carriage 목표값 (meter)")]
        public float slideExtendTarget = 0.45f;
        [Tooltip("슬라이드 수축 시 slot_carriage 목표값 (meter)")]
        public float slideRetractTarget = 0.0f;
        [Tooltip("슬라이드 이동 속도 (meter/sec)")]
        public float slideSpeed = 0.15f;

        [Header("Gripper Settings")]
        [Tooltip("그리퍼 닫힘 각도 (degree)")]
        public float gripperCloseAngle = 0f;
        [Tooltip("그리퍼 열림 각도 (degree)")]
        public float gripperOpenAngle = 30f;

        // 관절 참조 (ArticulationBody)
        private ArticulationBody abSlotCarriage;

        // 작업 진행 상태
        private bool taskRunning = false;

        void Start()
        {
            FindJoints();
            // RegisterServices();  // Python 시퀀서와 이중 등록 충돌 방지
            RegisterToteQuery();
        }

        void FindJoints()
        {
            // 로봇 하위에서 slot_carriage 관절 탐색
            foreach (var ab in GetComponentsInChildren<ArticulationBody>())
            {
                if (ab.gameObject.name == "slot_carriage")
                    abSlotCarriage = ab;
            }

            if (abSlotCarriage == null)
                Debug.LogWarning($"[ROS2TaskService] slot_carriage not found under {gameObject.name}");
            else
                Debug.Log($"[ROS2TaskService] slot_carriage found: {abSlotCarriage.gameObject.name}");
        }

        void RegisterServices()
        {
            var ros = ROSConnection.GetOrCreateInstance();

            ros.ImplementService<TriggerRequest, TriggerResponse>(
                $"/{robotNamespace}/task_pickup", HandlePickup);

            ros.ImplementService<TriggerRequest, TriggerResponse>(
                $"/{robotNamespace}/task_dropoff", HandleDropoff);

            ros.ImplementService<TriggerRequest, TriggerResponse>(
                $"/{robotNamespace}/task_restock", HandleRestock);

            Debug.Log($"[ROS2TaskService] Services registered: " +
                      $"/{robotNamespace}/task_pickup, task_dropoff, task_restock");
        }

        // =================================================================
        //  Service Handlers
        // =================================================================

        TriggerResponse HandlePickup(TriggerRequest request)
        {
            if (taskRunning)
                return new TriggerResponse { success = false, message = "Task already running" };

            Debug.Log($"[ROS2TaskService] PICKUP 시작");
            taskRunning = true;
            StartCoroutine(PickupSequence());

            // 동기 응답 — 코루틴 완료 대기는 별도 처리 필요
            // ImplementService가 async를 지원하므로 향후 전환 가능
            // 현재는 즉시 success 반환 (코루틴은 백그라운드 실행)
            return WaitForTask("Pickup");
        }

        TriggerResponse HandleDropoff(TriggerRequest request)
        {
            if (taskRunning)
                return new TriggerResponse { success = false, message = "Task already running" };

            Debug.Log($"[ROS2TaskService] DROPOFF 시작");
            taskRunning = true;
            StartCoroutine(DropoffSequence());
            return WaitForTask("Dropoff");
        }

        TriggerResponse HandleRestock(TriggerRequest request)
        {
            if (taskRunning)
                return new TriggerResponse { success = false, message = "Task already running" };

            Debug.Log($"[ROS2TaskService] RESTOCK 시작");
            taskRunning = true;
            StartCoroutine(RestockSequence());
            return WaitForTask("Restock");
        }

        TriggerResponse WaitForTask(string taskName)
        {
            // 코루틴 완료 대기 (동기 폴링)
            // NOTE: ImplementService 콜백은 메인 스레드에서 실행되므로
            //       코루틴이 즉시 완료되지 않음. 타임아웃 기반 대기 사용.
            float timeout = 30f;
            float elapsed = 0f;
            while (taskRunning && elapsed < timeout)
            {
                System.Threading.Thread.Sleep(100);
                elapsed += 0.1f;
            }

            if (taskRunning)
            {
                taskRunning = false;
                return new TriggerResponse { success = false, message = $"{taskName} timeout" };
            }

            return new TriggerResponse { success = true, message = $"{taskName} complete" };
        }

        // =================================================================
        //  Task Coroutines
        // =================================================================

        IEnumerator PickupSequence()
        {
            // 1. 슬라이드 확장
            yield return StartCoroutine(MoveSlide(slideExtendTarget));

            // 2. 그리퍼 닫기 (토트 그립)
            // TODO: 실제 그리퍼 제어 연동
            yield return new WaitForSeconds(0.5f);

            // 3. 슬라이드 수축 (토트 끌어오기)
            yield return StartCoroutine(MoveSlide(slideRetractTarget));

            Debug.Log("[ROS2TaskService] PICKUP 완료");
            taskRunning = false;
        }

        IEnumerator DropoffSequence()
        {
            // 1. 슬라이드 확장
            yield return StartCoroutine(MoveSlide(slideExtendTarget));

            // 2. 그리퍼 열기 (토트 릴리즈)
            yield return new WaitForSeconds(0.5f);

            // 3. 슬라이드 수축
            yield return StartCoroutine(MoveSlide(slideRetractTarget));

            Debug.Log("[ROS2TaskService] DROPOFF 완료");
            taskRunning = false;
        }

        IEnumerator RestockSequence()
        {
            // 1. 슬라이드 확장 (토트를 선반에 밀어넣기)
            yield return StartCoroutine(MoveSlide(slideExtendTarget));

            // 2. 그리퍼 열기
            yield return new WaitForSeconds(0.5f);

            // 3. 슬라이드 수축
            yield return StartCoroutine(MoveSlide(slideRetractTarget));

            Debug.Log("[ROS2TaskService] RESTOCK 완료");
            taskRunning = false;
        }

        // =================================================================
        //  Joint Control Helpers
        // =================================================================

        IEnumerator MoveSlide(float target)
        {
            if (abSlotCarriage == null)
            {
                Debug.LogWarning("[ROS2TaskService] slot_carriage is null, skipping slide");
                yield break;
            }

            float current = abSlotCarriage.jointPosition[0];
            float direction = Mathf.Sign(target - current);

            while (Mathf.Abs(current - target) > 0.005f)
            {
                current += direction * slideSpeed * Time.fixedDeltaTime;

                // 오버슈트 방지
                if (direction > 0 && current > target) current = target;
                if (direction < 0 && current < target) current = target;

                var drive = abSlotCarriage.xDrive;
                drive.target = current;
                abSlotCarriage.xDrive = drive;

                yield return new WaitForFixedUpdate();
            }

            Debug.Log($"[ROS2TaskService] Slide → {target:F3}m");
        }

        // =================================================================
        //  Tote Object Query (스캐너 실패 시 fallback)
        // =================================================================

        void RegisterToteQuery()
        {
            var ros = ROSConnection.GetOrCreateInstance();

            // String 토픽 구독: Python에서 "query" 보내면 물체 목록 publish
            ros.Subscribe<StringMsg>(
                $"/{robotNamespace}/tote_objects_query",
                OnToteObjectsQuery);

            ros.RegisterPublisher<StringMsg>(
                $"/{robotNamespace}/tote_objects");

            Debug.Log($"[ROS2TaskService] Tote query: " +
                      $"sub=/{robotNamespace}/tote_objects_query, " +
                      $"pub=/{robotNamespace}/tote_objects");
        }

        void OnToteObjectsQuery(StringMsg msg)
        {
            // toteItemsParent 하위 활성 물체들의 위치를 JSON으로 반환
            // arm 피벗 기준 로컬 좌표 (IK에 직접 사용 가능)
            var objects = new List<string>();

            Transform parent = toteItemsParent;
            if (parent == null)
            {
                // toteItemsParent 미설정 시 Items_Group 자동 탐색
                var groups = FindObjectsOfType<Transform>();
                foreach (var t in groups)
                {
                    if (t.name.Contains("Items_Group") || t.name.Contains("Tote_Items"))
                    {
                        parent = t;
                        break;
                    }
                }
            }

            if (parent == null)
            {
                PublishToteObjects("[]");
                Debug.LogWarning("[ROS2TaskService] toteItemsParent not found");
                return;
            }

            Vector3 pivotPos = armPivot != null
                ? armPivot.transform.position
                : transform.position;

            foreach (Transform child in parent)
            {
                if (!child.gameObject.activeInHierarchy) continue;

                // arm 피벗 기준 상대 위치
                Vector3 relPos = child.position - pivotPos;

                // Unity (X,Y,Z) → ROS (X=left/right, Y=up, Z=forward)
                // SCARA IK: target_x=left/right, target_z=forward
                Renderer rend = child.GetComponentInChildren<Renderer>();
                Vector3 size = rend != null ? rend.bounds.size : Vector3.one * 0.05f;

                // JSON 형식: {name, x, y, z, width, height, depth}
                objects.Add(string.Format(
                    "{{\"name\":\"{0}\",\"x\":{1:F4},\"y\":{2:F4},\"z\":{3:F4}," +
                    "\"width\":{4:F4},\"height\":{5:F4},\"depth\":{6:F4}}}",
                    child.name, relPos.x, relPos.y, relPos.z,
                    size.x, size.y, size.z));
            }

            string json = "[" + string.Join(",", objects) + "]";
            PublishToteObjects(json);
            Debug.Log($"[ROS2TaskService] Tote objects: {objects.Count} items");
        }

        void PublishToteObjects(string json)
        {
            var ros = ROSConnection.GetOrCreateInstance();
            var msg = new StringMsg { data = json };
            ros.Publish($"/{robotNamespace}/tote_objects", msg);
        }
    }
}
