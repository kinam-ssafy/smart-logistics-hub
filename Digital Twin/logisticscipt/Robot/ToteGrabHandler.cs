using UnityEngine;

/// <summary>
/// Tote 상태 머신. Tote 스스로 자신의 상태를 관리.
/// 로봇/테스트 코드는 Request 메서드만 호출하면 됨.
///
/// 상태:
///   Idle    : 선반 위 대기 (모든 물리 OFF)
///   Grabbed : 잡힌 상태 (Tote는 잡은 오브젝트를 따라 이동, 내부 아이템 물리 ON)
///   Placed  : 팔레트/목표 위치에 놓임 (모든 물리 OFF)
/// </summary>
[RequireComponent(typeof(Rigidbody))]
public class ToteGrabHandler : MonoBehaviour
{
    public enum ToteState { Idle, Grabbed, Placed }

    // ── 상태 ────────────────────────────────────────────────────────
    public ToteState State   { get; private set; } = ToteState.Idle;
    public Transform Grabber { get; private set; }

    /// <summary>
    /// true이면 외부(RobotToteGripper 등)가 위치를 제어하므로
    /// 이 스크립트의 FixedUpdate 위치 추적을 건너뜁니다.
    /// </summary>
    public bool ExternalTracking { get; set; }

    // ── 내부 ────────────────────────────────────────────────────────
    Rigidbody      rb;
    ToteController toteCtrl;

    Transform  followTarget;
    Vector3    followOffset;      // 월드 좌표 기준 오프셋 (grabber 회전 무관)

    Vector3    originalWorldPos;
    Quaternion originalWorldRot;
    Transform  originalParent;

    void Awake()
    {
        rb       = GetComponent<Rigidbody>();
        toteCtrl = GetComponent<ToteController>();

        rb.isKinematic = true;

        // Tote 상태는 ToteGrabHandler가 전담 관리.
        // Tote 자신의 InteractablePhysics 영구 비활성화.
        var ip = GetComponent<InteractablePhysics>();
        if (ip != null) ip.enabled = false;

        // 아이템 InteractablePhysics도 Idle 초기에 꺼둠.
        // 켜진 채로 있으면 팔이 Tote 근처에 닿는 것만으로 아이템이 튀어다님.
        SetInteractablePhysics(false);

        RecordOriginalTransform();
    }

    void Start()
    {
        // ToteController 유무와 관계없이 아이템 항상 숨김으로 시작
        SetItemsVisible(false);
    }

    void FixedUpdate()
    {
        if (ExternalTracking) return;  // 외부에서 위치 제어 중 → 중복 이동 방지
        if (State != ToteState.Grabbed || followTarget == null) return;

        rb.MovePosition(followTarget.position + followOffset);
        rb.MoveRotation(originalWorldRot); // 회전 고정 — 없으면 좌우 이동 시 Tote 비틀림
    }

    // ── Public API ───────────────────────────────────────────────────

    /// <summary>
    /// 잡기 요청. Idle 상태일 때만 수락.
    /// grabber: 매 프레임 위치를 추적할 Transform (로봇 팔 끝, 그리퍼 마운트 등)
    /// </summary>
    public bool RequestGrab(Transform grabber)
    {
        if (State != ToteState.Idle) return false;

        State        = ToteState.Grabbed;
        Grabber      = grabber;
        followTarget = grabber;
        followOffset = transform.position - grabber.position; // 월드 오프셋: 회전해도 Tote가 원호로 안 날아감

        IgnoreCollisionWithGrabber(grabber, true);

        // Tote 자체: Kinematic 유지 (Transform으로 제어)
        rb.isKinematic = true;

        // Tote + 아이템의 InteractablePhysics OFF → 외부 트리거 간섭 차단
        SetInteractablePhysics(false);

        // 아이템 물리 ON → 중력/충돌 적용, RL 그리퍼가 물리적으로 집을 수 있음
        SetItemPhysics(true);
        SetItemsVisible(true);

        Debug.Log($"[Tote] {name}: Grabbed by {grabber.name}");
        return true;
    }

    /// <summary>
    /// 놓기 요청. Grabbed 상태일 때만 수락.
    /// slot: 놓을 위치 (null이면 현재 위치에 드롭)
    /// newParent: 팔레트 등 새 부모 (null이면 최상위)
    /// </summary>
    public bool RequestRelease(Transform slot = null, Transform newParent = null)
    {
        if (State != ToteState.Grabbed) return false;

        IgnoreCollisionWithGrabber(Grabber, false);

        State        = ToteState.Placed;
        Grabber      = null;
        followTarget = null;

        if (slot != null)
        {
            transform.position = slot.position;
            transform.rotation = slot.rotation;
        }

        if (newParent != null)
            transform.SetParent(newParent, worldPositionStays: true);

        rb.isKinematic = true;

        // 팔레트에 놓인 시점: 아이템 물리 ON → RL 그리퍼가 안정된 상태에서 물리 접근 가능
        SetItemPhysics(true);

        // InteractablePhysics 복구 → RL 그리퍼 접촉 대기
        SetInteractablePhysics(true);

        Debug.Log($"[Tote] {name}: Released → Placed");
        return true;
    }

    /// <summary>
    /// 원래 선반 위치로 복귀.
    /// Grabbed / Placed 상태 모두에서 호출 가능.
    /// </summary>
    public bool RequestReturn()
    {
        if (State == ToteState.Idle) return false;

        IgnoreCollisionWithGrabber(Grabber, false);

        State        = ToteState.Idle;
        Grabber      = null;
        followTarget = null;

        if (originalParent != null)
            transform.SetParent(originalParent, worldPositionStays: false);

        transform.position = originalWorldPos;
        transform.rotation = originalWorldRot;

        rb.isKinematic = true;
        SetItemPhysics(false);
        SetItemsVisible(false);

        // InteractablePhysics 복구
        SetInteractablePhysics(true);

        Debug.Log($"[Tote] {name}: Returned to shelf");
        return true;
    }

    /// <summary>
    /// Play 시작 후 배치 완료 시점에 현재 위치를 원점으로 기록.
    /// </summary>
    public void RecordOriginalTransform()
    {
        originalParent   = transform.parent;
        originalWorldPos = transform.position;
        originalWorldRot = transform.rotation;
    }

    // ── 내부 헬퍼 ────────────────────────────────────────────────────

    void SetItemPhysics(bool active)
    {
        Transform ig = transform.Find("Items_Group");
        if (ig == null) return;

        foreach (var handler in ig.GetComponentsInChildren<ItemPhysicsHandler>())
        {
            if (active) handler.Activate();
            else        handler.Deactivate();
        }
    }

    /// <summary>
    /// Tote 자신 + Items_Group 하위 아이템의 InteractablePhysics를 일괄 ON/OFF.
    /// Grabbed 상태에서는 OFF → 외부 트리거가 아이템 물리를 건드리지 못하게 함.
    /// </summary>
    void SetInteractablePhysics(bool enabled)
    {
        // Tote 자신의 InteractablePhysics는 Awake에서 영구 비활성화 — 여기서 건드리지 않음.
        // 아이템의 InteractablePhysics만 제어 (RL 그리퍼 자동 감지용).
        Transform ig = transform.Find("Items_Group");
        if (ig == null) return;
        foreach (var itemIp in ig.GetComponentsInChildren<InteractablePhysics>(true))
            itemIp.enabled = enabled;
    }

    /// <summary>
    /// 잡기/놓기 시 Tote 콜라이더 ↔ 그리퍼 루트 콜라이더 충돌을 켜고 끔.
    /// 잡은 상태에서 플레이어/로봇이 Tote에 막히지 않도록.
    /// </summary>
    void IgnoreCollisionWithGrabber(Transform grabber, bool ignore)
    {
        if (grabber == null) return;

        // Items_Group 하위 아이템은 제외 — 그리퍼가 아이템과 물리 충돌 가능해야 함
        var toteColliders    = new System.Collections.Generic.List<Collider>();
        toteColliders.AddRange(GetComponents<Collider>()); // Tote 자체 콜라이더만
        foreach (Transform child in transform)
        {
            if (child.name == "Items_Group") continue; // 아이템 건너뛰기
            toteColliders.AddRange(child.GetComponentsInChildren<Collider>());
        }

        var grabberColliders = grabber.root.GetComponentsInChildren<Collider>();

        foreach (var tc in toteColliders)
            foreach (var gc in grabberColliders)
                if (tc.enabled && gc.enabled)
                    Physics.IgnoreCollision(tc, gc, ignore);
    }

    void SetItemsVisible(bool visible)
    {
        if (toteCtrl != null)
        {
            toteCtrl.SetItemsVisible(visible);
            return;
        }
        Transform ig = transform.Find("Items_Group");
        if (ig == null) return;
        foreach (var r in ig.GetComponentsInChildren<Renderer>(true))
            r.enabled = visible;
    }
}
