using System.Collections;
using UnityEngine;

/// <summary>
/// On-Demand Physics: 지정 태그 오브젝트와 접촉 시에만 Rigidbody 활성화.
/// CharacterController 기반 플레이어/로봇과도 호환 (OnTriggerEnter 사용).
/// 퇴장 딜레이로 CharacterController 미세이동에 의한 트리거 지터 방지.
/// </summary>
[RequireComponent(typeof(Rigidbody))]
public class InteractablePhysics : MonoBehaviour
{
    [Tooltip("이 태그를 가진 오브젝트와 접촉 시에만 물리 활성화. 비워두면 모든 접촉에 반응.")]
    public string activatorTag = "Robot";

    [Tooltip("트리거 퇴장 후 비활성화까지 대기 시간 (초). CharacterController 지터 방지용.")]
    public float deactivateDelay = 0.15f;

    Rigidbody rb;
    int contactCount;
    Coroutine deactivateCoroutine;

    void Awake()
    {
        rb             = GetComponent<Rigidbody>();
        rb.isKinematic = true;
        contactCount   = 0;

        EnsureTriggerCollider();
    }

    void OnDisable()
    {
        StopAllCoroutines();
        deactivateCoroutine = null;
        contactCount = 0;
        if (rb != null) rb.isKinematic = true;
    }

    void OnTriggerEnter(Collider other)
    {
        if (!ShouldActivate(other.gameObject)) return;

        contactCount++;

        // 퇴장 대기 중이었다면 취소
        if (deactivateCoroutine != null)
        {
            StopCoroutine(deactivateCoroutine);
            deactivateCoroutine = null;
        }

        if (contactCount == 1)
            Activate();
    }

    void OnTriggerExit(Collider other)
    {
        if (!ShouldActivate(other.gameObject)) return;

        contactCount = Mathf.Max(0, contactCount - 1);

        if (contactCount == 0)
        {
            if (deactivateCoroutine != null) StopCoroutine(deactivateCoroutine);
            deactivateCoroutine = StartCoroutine(DelayedDeactivate());
        }
    }

    IEnumerator DelayedDeactivate()
    {
        yield return new WaitForSeconds(deactivateDelay);
        if (contactCount == 0)
            Deactivate();
        deactivateCoroutine = null;
    }

    void Activate()
    {
        rb.isKinematic = false;
        Debug.Log($"[InteractablePhysics] {name}: 물리 활성화");
    }

    void Deactivate()
    {
        rb.isKinematic = true;
        Debug.Log($"[InteractablePhysics] {name}: 물리 비활성화");
    }

    bool ShouldActivate(GameObject other)
    {
        if (string.IsNullOrEmpty(activatorTag)) return true;
        return other.CompareTag(activatorTag);
    }

    void EnsureTriggerCollider()
    {
        foreach (var c in GetComponents<Collider>())
            if (c.isTrigger) return;

        var boxes = GetComponents<BoxCollider>();
        if (boxes.Length == 0) return;

        Bounds combined = boxes[0].bounds;
        for (int i = 1; i < boxes.Length; i++)
            combined.Encapsulate(boxes[i].bounds);

        var trigger = gameObject.AddComponent<BoxCollider>();
        trigger.isTrigger = true;
        trigger.center = transform.InverseTransformPoint(combined.center);
        trigger.size   = new Vector3(
            combined.size.x / transform.lossyScale.x,
            combined.size.y / transform.lossyScale.y,
            combined.size.z / transform.lossyScale.z
        );
    }
}
