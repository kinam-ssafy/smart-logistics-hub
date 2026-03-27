using System.Collections.Generic;
using System.Reflection;
using UnityEngine;
using UnityEngine.Rendering.Universal;
using RobotFMS.Zone;

/// <summary>
/// 지정한 수만큼 로봇을 ChargingSlot에 소환하고
/// 각 로봇의 모든 ROS2 컴포넌트에 robotNamespace를 자동 주입합니다.
///
/// 사용법: StartupUI에서 Spawn(count) 호출
/// </summary>
public class RobotSpawner : MonoBehaviour
{
    [Header("로봇 프리팹")]
    public GameObject robotPrefab;

    [Header("네임스페이스 포맷 (예: robot_{0:D2} → robot_01)")]
    public string namespaceFormat = "robot_{0:D2}";

    [Header("소환된 로봇 목록 (런타임 확인용)")]
    [SerializeField] List<GameObject> spawnedRobots = new();

    // 소환된 로봇 외부 접근용
    public IReadOnlyList<GameObject> SpawnedRobots => spawnedRobots;

    // ═══════════════════════════════════════════════════════════
    //  메인 진입점
    // ═══════════════════════════════════════════════════════════
    /// <summary>count개의 로봇을 ChargingSlot에 소환합니다.</summary>
    public void Spawn(int count)
    {
        if (robotPrefab == null)
        {
            Debug.LogError("[RobotSpawner] robotPrefab이 비어 있습니다!");
            return;
        }

        count = Mathf.Clamp(count, 1, 50);

        // 기존 소환 로봇 제거
        foreach (var r in spawnedRobots)
            if (r != null) Destroy(r);
        spawnedRobots.Clear();

        // ChargingSlot 수집 + 번호순 정렬
        var slots = CollectChargingSlots(count);
        if (slots.Count < count)
        {
            Debug.LogWarning($"[RobotSpawner] ChargingSlot이 {slots.Count}개뿐 → {slots.Count}대만 소환");
            count = slots.Count;
        }

        // 로봇 소환
        for (int i = 0; i < count; i++)
        {
            string ns = string.Format(namespaceFormat, i + 1);
            GameObject robot = SpawnOne(slots[i], ns, i);
            spawnedRobots.Add(robot);
        }

        Debug.Log($"[RobotSpawner] {count}대 소환 완료");
    }

    // ═══════════════════════════════════════════════════════════
    //  ChargingSlot 수집
    // ═══════════════════════════════════════════════════════════
    static List<Transform> CollectChargingSlots(int needed)
    {
        var result = new List<Transform>();

        for (int i = 1; i <= 50; i++)
        {
            string name = $"ChargingSlot_{i:D3}";
            var go = GameObject.Find(name);
            if (go != null)
                result.Add(go.transform);

            if (result.Count >= needed) break;
        }

        // 번호 순서대로 이미 탐색했으므로 추가 정렬 불필요
        return result;
    }

    // ═══════════════════════════════════════════════════════════
    //  로봇 1대 소환
    // ═══════════════════════════════════════════════════════════
    GameObject SpawnOne(Transform slot, string ns, int index)
    {
        Vector3    pos = slot.position;
        Quaternion rot = slot.rotation * Quaternion.Euler(0f, 180f, 0f);

        // ChargingSlot Y 오프셋 보정 (바닥 관통 방지)
        pos.y = Mathf.Max(pos.y, 0f);

        GameObject robot = Instantiate(robotPrefab, pos, rot);
        robot.name = $"Robot_{ns}";

        // 루트 ArticulationBody immovable 설정 (중력으로 무너지는 현상 방지)
        var rootAB = robot.GetComponent<ArticulationBody>();
        if (rootAB != null) rootAB.immovable = true;

        // 로봇 내 모든 카메라 비활성화 (URP Additional Camera 에러 방지)
        foreach (var cam in robot.GetComponentsInChildren<Camera>(true))
        {
            cam.enabled = false;
            var urpData = cam.GetComponent<UniversalAdditionalCameraData>();
            if (urpData != null) urpData.enabled = false;
        }

        // robotNamespace 필드를 가진 모든 MonoBehaviour에 주입
        InjectNamespace(robot, ns);

        // RobotIdentifier 설정 (Zone 감지용)
        var identifier = robot.GetComponentInChildren<RobotIdentifier>();
        if (identifier != null)
            identifier.robotId = ns;
        else
            Debug.LogWarning($"[RobotSpawner] {robot.name}: RobotIdentifier 없음");

        return robot;
    }

    // ═══════════════════════════════════════════════════════════
    //  네임스페이스 리플렉션 주입
    //  robotNamespace 필드를 가진 모든 MonoBehaviour에 값 설정
    // ═══════════════════════════════════════════════════════════
    static void InjectNamespace(GameObject root, string ns)
    {
        foreach (var mb in root.GetComponentsInChildren<MonoBehaviour>(true))
        {
            if (mb == null) continue;

            FieldInfo field = mb.GetType().GetField(
                "robotNamespace",
                BindingFlags.Public | BindingFlags.Instance);

            if (field != null && field.FieldType == typeof(string))
            {
                field.SetValue(mb, ns);
            }
        }
    }
}
