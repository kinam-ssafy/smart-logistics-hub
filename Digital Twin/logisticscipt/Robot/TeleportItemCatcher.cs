using UnityEngine;
using System.Collections;
using System.Collections.Generic;

/// <summary>
/// TeleportRoot 이동 시 place된 물체가 로봇에서 빠져나가는 것을 방지.
///
/// 동작 원리:
///   1. slot_carriage 하위 모든 콜라이더에 CollisionForwarder를 자동 부착
///   2. EnableCatching() 호출 시 catching 윈도우 시작
///   3. 윈도우 동안 slot_carriage 하위와 충돌하는 외부 물체를 로봇 자식으로 편입
///   4. catchDuration 후 자동 비활성화 (arm_carriage 복귀 전 안전 종료)
///   5. 반출 구역 도착 시 ReleaseCaughtItems()로 물체 일괄 해제
///
/// 로봇 루트에 컴포넌트로 추가. ROS2ToteGripSubscriber가 자동 연동.
/// </summary>
public class TeleportItemCatcher : MonoBehaviour
{
    [Tooltip("catching 활성 후 자동 비활성화까지 시간 (초). ARM_HOME 전에 꺼져야 함.")]
    public float catchDuration = 1.5f;

    [Tooltip("slot_carriage Transform (비워두면 자동 탐색)")]
    public Transform slotCarriage;

    public bool IsCatching { get; private set; }
    public int CaughtCount => caughtItems.Count;

    private List<CaughtItem> caughtItems = new List<CaughtItem>();
    private Coroutine catchCoroutine;

    struct CaughtItem
    {
        public Transform transform;
        public Rigidbody rb;
        public bool wasKinematic;
        public Collider[] colliders;
    }

    void Start()
    {
        if (slotCarriage == null)
            slotCarriage = FindDeepChild(transform, "slot_carriage");

        if (slotCarriage != null)
        {
            int count = SetupForwarders();
            Debug.Log($"[ItemCatcher] slot_carriage 발견, {count}개 콜라이더 모니터링 중");
        }
        else
        {
            Debug.LogWarning("[ItemCatcher] slot_carriage를 찾을 수 없음!");
        }
    }

    int SetupForwarders()
    {
        int count = 0;
        var colliders = slotCarriage.GetComponentsInChildren<Collider>(true);
        foreach (var col in colliders)
        {
            var fwd = col.gameObject.GetComponent<CollisionForwarder>();
            if (fwd == null)
                fwd = col.gameObject.AddComponent<CollisionForwarder>();
            fwd.catcher = this;
            count++;
        }
        return count;
    }

    // ── Public API ─────────────────────────────────────────────────

    /// <summary>
    /// 물체를 즉시 로봇 자식으로 편입.
    /// RETURN_HOME 완료 후 호출 — 물체가 자연스러운 위치에 안착된 상태.
    /// </summary>
    public void CatchImmediate(Transform item)
    {
        if (item == null) return;

        var rb = item.GetComponent<Rigidbody>();
        var colliders = item.GetComponentsInChildren<Collider>();

        var caught = new CaughtItem
        {
            transform = item,
            rb = rb,
            wasKinematic = rb != null && rb.isKinematic,
            colliders = colliders
        };

        if (rb != null)
        {
            rb.velocity = Vector3.zero;
            rb.angularVelocity = Vector3.zero;
            rb.isKinematic = true;
        }

        foreach (var col in colliders)
            col.enabled = false;

        // slot_carriage의 자식으로 편입 — 슬롯 리프트 시 함께 이동
        Transform catchParent = slotCarriage != null ? slotCarriage : transform;
        item.SetParent(catchParent, worldPositionStays: true);
        caughtItems.Add(caught);

        Debug.Log($"[ItemCatcher] CAUGHT '{item.name}' → {catchParent.name} (총 {caughtItems.Count}개)");
    }

    /// <summary>
    /// catching 윈도우 시작. catchDuration 후 자동 비활성화.
    /// </summary>
    public void EnableCatching()
    {
        if (catchCoroutine != null)
            StopCoroutine(catchCoroutine);

        IsCatching = true;
        catchCoroutine = StartCoroutine(AutoDisableCatching());
        Debug.Log("[ItemCatcher] Catching ENABLED");
    }

    /// <summary>
    /// catching 즉시 비활성화 (자동 비활성화 전에 수동으로 끌 때).
    /// </summary>
    public void DisableCatching()
    {
        if (catchCoroutine != null)
        {
            StopCoroutine(catchCoroutine);
            catchCoroutine = null;
        }
        IsCatching = false;
        Debug.Log("[ItemCatcher] Catching DISABLED");
    }

    // /// <summary>
    // /// 캐치된 모든 물체를 해제하여 월드에 놓음.
    // /// </summary>
    // public void ReleaseCaughtItems()
    // {
    //     DisableCatching();
    //
    //     int count = 0;
    //     foreach (var item in caughtItems)
    //     {
    //         if (item.transform == null) continue;
    //
    //         item.transform.SetParent(null);
    //
    //         if (item.colliders != null)
    //             foreach (var col in item.colliders)
    //                 if (col != null) col.enabled = true;
    //
    //         if (item.rb != null)
    //             item.rb.isKinematic = item.wasKinematic;
    //
    //         count++;
    //     }
    //
    //     caughtItems.Clear();
    //     Debug.Log($"[ItemCatcher] {count}개 물체 해제 완료");
    // }

    /// <summary>
    /// 캐치된 모든 물체를 해제 후 삭제 (반출 구역 도착 시 호출).
    /// </summary>
    public void DestroyCaughtItems()
    {
        DisableCatching();

        int count = 0;
        foreach (var item in caughtItems)
        {
            if (item.transform == null) continue;
            item.transform.SetParent(null);
            Destroy(item.transform.gameObject);
            count++;
        }

        caughtItems.Clear();
        Debug.Log($"[ItemCatcher] {count}개 물체 삭제 완료 (dropoff)");
    }

    // ── CollisionForwarder에서 호출 ─────────────────────────────────

    public void OnChildCollision(Collision collision)
    {
        if (!IsCatching) return;

        Rigidbody rb = collision.rigidbody;
        if (rb == null) return;

        // 로봇 자체 부품 무시
        if (rb.transform.root == transform) return;

        // 이미 캐치된 물체 무시
        for (int i = 0; i < caughtItems.Count; i++)
            if (caughtItems[i].transform == rb.transform) return;

        // ── 캐치 ──
        var item = new CaughtItem
        {
            transform = rb.transform,
            rb = rb,
            wasKinematic = rb.isKinematic,
            colliders = rb.GetComponentsInChildren<Collider>()
        };

        // 물리 정지 → kinematic → 콜라이더 OFF → 로봇 자식으로 편입
        rb.velocity = Vector3.zero;
        rb.angularVelocity = Vector3.zero;
        rb.isKinematic = true;

        foreach (var col in item.colliders)
            col.enabled = false;

        rb.transform.SetParent(transform, worldPositionStays: true);
        caughtItems.Add(item);

        Debug.Log($"[ItemCatcher] CAUGHT '{rb.name}' (총 {caughtItems.Count}개)");
    }

    // ── 내부 ────────────────────────────────────────────────────────

    IEnumerator AutoDisableCatching()
    {
        yield return new WaitForSeconds(catchDuration);
        IsCatching = false;
        catchCoroutine = null;
        Debug.Log("[ItemCatcher] Catching 자동 비활성화");
    }

    Transform FindDeepChild(Transform parent, string name)
    {
        foreach (Transform child in parent)
        {
            if (child.name == name) return child;
            Transform result = FindDeepChild(child, name);
            if (result != null) return result;
        }
        return null;
    }
}
