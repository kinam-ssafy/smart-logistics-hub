using System;
using System.Collections;
using System.Collections.Generic;
using UnityEngine;

namespace RobotFMS.Zone
{
    public enum ZoneType
    {
        Error,
        Charging,
        Idle,
        PickStation,
        Export,
    }

    /// <summary>
    /// 모든 Zone 타입 공통 런타임 컴포넌트.
    /// Y 좌표를 무시하고 XZ 평면 기준으로만 로봇 진입/이탈을 감지합니다.
    /// BoxCollider는 크기/위치 참조용으로만 사용 (isTrigger=true, 물리/라이다 영향 없음).
    /// 로봇이 dwellTime 초 동안 머무르면 OnRobotResolved 이벤트 발생.
    /// </summary>
    [RequireComponent(typeof(BoxCollider))]
    public class RobotZone : MonoBehaviour
    {
        [Header("Zone Info")]
        public ZoneType zoneType  = ZoneType.Error;
        public int      zoneId    = 0;
        public string   zoneName  = "";
        public string   category  = "";   // PickStation 전용 (A~G), 나머지는 빈 문자열

        [Header("Dwell")]
        [Tooltip("이 시간 동안 머무르면 Resolved 이벤트 발생 (초, 0 = 즉시)")]
        public float dwellTime = 3f;

        [Header("Detection")]
        [Tooltip("XZ 감지 폴링 간격 (초). 낮을수록 반응 빠르지만 CPU 비용 증가.")]
        public float pollInterval = 0.1f;

        [Header("Visual (Editor only)")]
        public Color gizmoColor = new Color(1f, 0.2f, 0.2f, 0.25f);

        // ── 이벤트 ────────────────────────────────────────────────────────
        public event Action<string, RobotZone> OnRobotEntered;
        public event Action<string, RobotZone> OnRobotResolved;
        public event Action<string, RobotZone> OnRobotExited;

        // ── 내부 상태 ─────────────────────────────────────────────────────
        readonly Dictionary<string, Coroutine> _dwellTimers = new();
        readonly HashSet<string>               _inside      = new();
        BoxCollider _col;

        // ── 초기화 ────────────────────────────────────────────────────────
        void Awake()
        {
            _col = GetComponent<BoxCollider>();
            _col.isTrigger = true;   // 물리 충돌 없음, 라이다도 Queries Hit Triggers=false 시 무시
        }

        void Start() => StartCoroutine(PollRoutine());

        void OnDisable()
        {
            // 비활성화 시 내부에 있던 로봇 전부 퇴장 처리
            foreach (var id in new List<string>(_inside))
                HandleExit(id);
        }

        // ── XZ 폴링 ───────────────────────────────────────────────────────
        IEnumerator PollRoutine()
        {
            var wait = new WaitForSeconds(pollInterval);
            while (true)
            {
                yield return wait;
                CheckRobots();
            }
        }

        void CheckRobots()
        {
            // 현재 프레임의 XZ 내부 로봇 집합
            var currentInside = new HashSet<string>();

            var robots = RobotRegistry.All;
            foreach (var robot in robots)
            {
                if (robot == null) continue;
                if (IsInsideXZ(robot.transform.position))
                    currentInside.Add(robot.robotId);
            }

            // 새로 진입한 로봇
            foreach (var id in currentInside)
                if (!_inside.Contains(id)) HandleEnter(id);

            // 이탈한 로봇
            foreach (var id in new List<string>(_inside))
                if (!currentInside.Contains(id)) HandleExit(id);

            _inside.Clear();
            foreach (var id in currentInside) _inside.Add(id);
        }

        // ── XZ 범위 체크 (Y 무시) ─────────────────────────────────────────
        bool IsInsideXZ(Vector3 worldPos)
        {
            // 로컬 좌표로 변환 (Zone 회전 고려)
            Vector3 local = transform.InverseTransformPoint(worldPos);
            Vector3 half  = _col.size * 0.5f;
            Vector3 c     = _col.center;

            return Mathf.Abs(local.x - c.x) <= half.x &&
                   Mathf.Abs(local.z - c.z) <= half.z;
        }

        // ── 진입/이탈 처리 ────────────────────────────────────────────────
        void HandleEnter(string robotId)
        {
            OnRobotEntered?.Invoke(robotId, this);

            if (dwellTime > 0f)
            {
                var c = StartCoroutine(DwellRoutine(robotId));
                _dwellTimers[robotId] = c;
            }
            // dwellTime=0 이면 entered/exited만 사용 (resolved 없음)
        }

        void HandleExit(string robotId)
        {
            if (_dwellTimers.TryGetValue(robotId, out var c))
            {
                StopCoroutine(c);
                _dwellTimers.Remove(robotId);
            }
            _inside.Remove(robotId);
            OnRobotExited?.Invoke(robotId, this);
        }

        // ── Dwell 타이머 ──────────────────────────────────────────────────
        IEnumerator DwellRoutine(string robotId)
        {
            yield return new WaitForSeconds(dwellTime);
            _dwellTimers.Remove(robotId);
            OnRobotResolved?.Invoke(robotId, this);
        }

        // ── Gizmo ─────────────────────────────────────────────────────────
#if UNITY_EDITOR
        void OnDrawGizmos()
        {
            var col = GetComponent<BoxCollider>();
            if (col == null) return;

            Gizmos.color = gizmoColor;
            Matrix4x4 old = Gizmos.matrix;
            Gizmos.matrix = Matrix4x4.TRS(
                transform.TransformPoint(col.center),
                transform.rotation,
                transform.lossyScale);
            Gizmos.DrawCube(Vector3.zero, col.size);

            Gizmos.color = new Color(gizmoColor.r, gizmoColor.g, gizmoColor.b, 1f);
            Gizmos.DrawWireCube(Vector3.zero, col.size);
            Gizmos.matrix = old;

            UnityEditor.Handles.Label(
                transform.position + Vector3.up * 1.5f,
                $"[{zoneType}] {zoneName}");
        }
#endif
    }
}
