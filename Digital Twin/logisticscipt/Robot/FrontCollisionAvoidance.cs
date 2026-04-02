using UnityEngine;
using RobotFMS.Zone;

namespace GiraffeBot.Robot
{
    /// <summary>
    /// 전방 충돌 회피: 이동 방향 전방 직사각형 영역 내에 다른 로봇이 있으면 cmd_vel 차단.
    /// ID 우선순위: 번호 낮은 로봇이 우선 통과, 높은 로봇이 양보.
    /// RobotRegistry.All 순회 — Physics 미사용, 벡터 연산만.
    /// </summary>
    public class FrontCollisionAvoidance : MonoBehaviour
    {
        [Header("Settings")]
        [Tooltip("전방 감지 거리 (m)")]
        public float detectDistance = 1.0f;

        [Tooltip("감지 영역 반폭 (m). 로봇 폭의 절반 + 여유")]
        public float detectHalfWidth = 0.4f;

        [Tooltip("감지 체크 주기 (초). 0이면 매 FixedUpdate")]
        public float checkInterval = 0.1f;

        [Header("Debug")]
        public bool showGizmo = false;

        [HideInInspector]
        public string robotNamespace = "robot_01";

        [System.NonSerialized]
        public bool isBlocked = false;

        float sqrMaxRange;
        float nextCheckTime;
        RobotIdentifier selfId;
        int selfIdNum = -1;

        void Start()
        {
            // 대각선 최대 거리 (사각형 꼭짓점) — 빠른 거리 필터용
            float maxRange = Mathf.Sqrt(detectDistance * detectDistance + detectHalfWidth * detectHalfWidth);
            sqrMaxRange = maxRange * maxRange;

            selfId = GetComponentInParent<RobotIdentifier>();
            if (selfId == null)
                selfId = GetComponentInChildren<RobotIdentifier>();

            selfIdNum = ParseIdNumber(selfId != null ? selfId.robotId : robotNamespace);
        }

        /// <summary>
        /// 이동 직전 호출. worldMoveDir: 정규화된 월드 이동 방향.
        /// true 반환 시 전방 장애물 → 정지.
        /// </summary>
        public bool CheckBlocked(Vector3 worldMoveDir)
        {
            if (checkInterval > 0f && Time.time < nextCheckTime)
                return isBlocked;

            nextCheckTime = Time.time + checkInterval;
            isBlocked = false;

            Vector3 myPos = transform.root.position;
            Vector3 fwd = new Vector3(worldMoveDir.x, 0f, worldMoveDir.z);
            float fwdMag = fwd.magnitude;
            if (fwdMag < 0.001f) return false;
            fwd /= fwdMag;

            // 전방 직교 벡터 (오른쪽)
            Vector3 right = new Vector3(fwd.z, 0f, -fwd.x);

            var robots = RobotRegistry.All;
            int count = robots.Count;

            for (int i = 0; i < count; i++)
            {
                var other = robots[i];
                if (other == null || other == selfId) continue;

                // ID 우선순위: 내 번호가 더 낮으면 → 상대를 무시 (내가 우선 통과)
                int otherId = ParseIdNumber(other.robotId);
                if (selfIdNum < otherId) continue;

                Vector3 toOther = other.transform.position - myPos;
                toOther.y = 0f;

                float sqrDist = toOther.sqrMagnitude;
                if (sqrDist > sqrMaxRange || sqrDist < 0.001f) continue;

                // 직사각형 판정: 전방 투영 & 측면 투영
                float forwardDist = Vector3.Dot(toOther, fwd);
                if (forwardDist < 0f || forwardDist > detectDistance) continue;

                float lateralDist = Mathf.Abs(Vector3.Dot(toOther, right));
                if (lateralDist > detectHalfWidth) continue;

                isBlocked = true;
                break;
            }

            return isBlocked;
        }

        /// "robot_01" → 1, "robot_12" → 12. 파싱 실패 시 int.MaxValue
        static int ParseIdNumber(string id)
        {
            if (string.IsNullOrEmpty(id)) return int.MaxValue;
            int last = id.LastIndexOf('_');
            if (last < 0 || last >= id.Length - 1) return int.MaxValue;
            return int.TryParse(id.Substring(last + 1), out int num) ? num : int.MaxValue;
        }

#if UNITY_EDITOR
        void OnDrawGizmosSelected()
        {
            if (!showGizmo) return;
            Gizmos.color = isBlocked ? Color.red : Color.green;
            Gizmos.DrawWireSphere(transform.position, detectDistance);
        }
#endif
    }
}
