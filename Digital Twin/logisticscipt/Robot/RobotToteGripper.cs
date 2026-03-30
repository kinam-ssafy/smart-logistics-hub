using UnityEngine;

/// <summary>
/// 로봇의 Tote 집기 인터페이스.
/// GripTote() 시 오프셋 저장 → LateUpdate에서 매 프레임 토트 위치 갱신.
/// SetParent 안 씀 → 스케일 문제 없음.
/// </summary>
public class RobotToteGripper : MonoBehaviour
{
    [Tooltip("Tote 감지 반경 (m)")]
    public float detectionRadius = 2.0f;

    [Tooltip("Tote가 추적할 기준점. 비워두면 이 Transform 사용.")]
    public Transform mountPoint;

    [Tooltip("놓을 슬롯. 비워두면 현재 위치에 드롭.")]
    public Transform placeSlot;

    [Tooltip("놓은 후의 부모 (팔레트 등). 비워두면 최상위.")]
    public Transform palettParent;

    ToteGrabHandler heldTote;
    Vector3 grabOffset;  // grip 시점의 월드 오프셋 (tote - mountPoint)

    public bool IsHoldingTote => heldTote != null;
    public ToteGrabHandler HeldTote => heldTote;

    void Awake()
    {
        if (mountPoint == null) mountPoint = transform;
    }

    // ── 매 프레임 토트 위치 추적 (이 스크립트는 vac_grip_left에 있으므로 확실히 동작) ──

    void FixedUpdate()
    {
        if (heldTote == null) return;

        Vector3 prevPos = heldTote.transform.position;
        Vector3 newPos = mountPoint.position + grabOffset;
        heldTote.transform.position = newPos;

        // 토트 이동량만큼 아이템 Rigidbody도 이동 (동적 RB는 부모를 안 따라감)
        Vector3 delta = newPos - prevPos;
        if (delta.sqrMagnitude < 0.000001f) return;

        Transform ig = heldTote.transform.Find("Items_Group");
        if (ig == null) return;

        foreach (Transform child in ig)
        {
            if (!child.gameObject.activeInHierarchy) continue;
            var rb = child.GetComponent<Rigidbody>();
            if (rb != null && !rb.isKinematic)
                rb.MovePosition(rb.position + delta);
        }
    }

    void LateUpdate()
    {
        // 렌더링 직전 최종 위치 보정
        if (heldTote == null) return;
        heldTote.transform.position = mountPoint.position + grabOffset;
    }

    // ── Public API ───────────────────────────────────────────────────

    public bool GripTote()
    {
        if (heldTote != null)
        {
            Debug.Log("[Gripper] Already holding a tote");
            return false;
        }

        ToteGrabHandler tote = FindNearest();
        if (tote == null)
        {
            Debug.LogWarning($"[Gripper] No ToteGrabHandler found within {detectionRadius}m of {mountPoint.position}");
            return false;
        }

        if (!tote.RequestGrab(mountPoint)) return false;

        // 오프셋 저장 → LateUpdate에서 매 프레임 추적
        grabOffset = tote.transform.position - mountPoint.position;
        heldTote = tote;
        tote.ExternalTracking = true;  // RobotToteGripper.LateUpdate가 위치 제어 담당

        Debug.Log($"[Gripper] Gripped '{tote.name}', offset={grabOffset}");
        return true;
    }

    public bool ReleaseTote()
    {
        if (heldTote == null) return false;

        heldTote.ExternalTracking = false;  // 위치 제어 해제
        bool ok = heldTote.RequestRelease(placeSlot, palettParent);
        heldTote = null;
        return ok;
    }

    public bool ReturnTote()
    {
        if (heldTote == null) return false;

        heldTote.ExternalTracking = false;  // 위치 제어 해제
        bool ok = heldTote.RequestReturn();
        heldTote = null;
        return ok;
    }

    // ── 내부 ────────────────────────────────────────────────────────

    ToteGrabHandler FindNearest()
    {
        Collider[] hits = Physics.OverlapSphere(mountPoint.position, detectionRadius);
        ToteGrabHandler best = null;
        float bestDist = float.MaxValue;

        foreach (var col in hits)
        {
            var h = col.GetComponentInParent<ToteGrabHandler>();

            if (h == null)
            {
                if (col.GetComponentInParent<ToteController>() != null)
                    Debug.LogWarning($"[Gripper] '{col.transform.root.name}' : ToteController는 있지만 ToteGrabHandler 없음");
                continue;
            }

            if (h.State != ToteGrabHandler.ToteState.Idle)
                continue;

            float d = Vector3.Distance(mountPoint.position, h.transform.position);
            if (d < bestDist) { bestDist = d; best = h; }
        }
        return best;
    }

    void OnDrawGizmosSelected()
    {
        if (mountPoint == null) return;
        Gizmos.color = IsHoldingTote ? Color.green : Color.yellow;
        Gizmos.DrawWireSphere(mountPoint.position, detectionRadius);
    }
}
