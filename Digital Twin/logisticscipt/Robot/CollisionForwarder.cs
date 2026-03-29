using UnityEngine;

/// <summary>
/// slot_carriage 하위 콜라이더에 자동 부착되어 충돌 이벤트를 TeleportItemCatcher로 전달.
/// TeleportItemCatcher.Start()에서 자동 추가됨 — 수동 부착 불필요.
/// </summary>
public class CollisionForwarder : MonoBehaviour
{
    [HideInInspector]
    public TeleportItemCatcher catcher;

    void OnCollisionEnter(Collision collision)
    {
        if (catcher != null)
            catcher.OnChildCollision(collision);
    }
}
