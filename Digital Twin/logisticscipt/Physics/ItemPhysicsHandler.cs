using UnityEngine;

/// <summary>
/// 개별 아이템의 물리 상태를 자체 관리.
/// ToteGrabHandler가 Activate/Deactivate를 호출하면
/// 이 컴포넌트가 Rigidbody/MeshCollider/drag 등을 처리.
/// PhysicsActivationSetupTool로 Items_Group 하위에 일괄 추가.
/// </summary>
[RequireComponent(typeof(Rigidbody))]
public class ItemPhysicsHandler : MonoBehaviour
{
    [Header("물리 설정")]
    [Tooltip("활성화 시 질량 (kg)")]
    public float mass = 7.5f;
    [Tooltip("선형 감쇠 — 높을수록 충격 후 빠르게 안정됨")]
    public float linearDrag = 3f;
    [Tooltip("회전 감쇠")]
    public float angularDrag = 3f;

    Rigidbody rb;
    Collider[] _colliders;

    void Awake()
    {
        rb = GetComponent<Rigidbody>();
        rb.isKinematic = true;

        // Non-convex MeshCollider는 non-kinematic Rigidbody와 함께 쓸 수 없으므로 미리 변환
        foreach (var mc in GetComponentsInChildren<MeshCollider>())
            mc.convex = true;

        // Collider 캐시 후 비활성화 → broadphase에서 제외 (Physics.UpdateBodies 절감)
        _colliders = GetComponentsInChildren<Collider>();
        foreach (var c in _colliders) c.enabled = false;
    }

    /// <summary>Tote가 집힐 때 ToteGrabHandler에서 호출</summary>
    public void Activate()
    {
        foreach (var c in _colliders) c.enabled = true;

        rb.mass        = mass;
        rb.drag        = linearDrag;
        rb.angularDrag = angularDrag;
        // ContinuousSpeculative: static·kinematic·dynamic 모든 타입 대상 CCD
        // Continuous는 kinematic(Tote 벽)에 CCD 미적용 → 작은 아이템 터널링 발생
        // 회오리 현상의 실제 원인은 transform 텔레포트였고 MovePosition으로 이미 해결됨
        rb.collisionDetectionMode = CollisionDetectionMode.ContinuousSpeculative;

        rb.velocity        = Vector3.zero;
        rb.angularVelocity = Vector3.zero;
        rb.isKinematic     = false;
    }

    /// <summary>Tote가 놓일 때 ToteGrabHandler에서 호출</summary>
    public void Deactivate()
    {
        rb.collisionDetectionMode = CollisionDetectionMode.Discrete;
        rb.drag        = 0f;
        rb.angularDrag = 0.05f;
        rb.isKinematic = true;

        foreach (var c in _colliders) c.enabled = false;
    }
}
