using UnityEngine;

/// <summary>
/// 개별 Tote에 부착되는 컴포넌트.
/// 상품 정보를 보유하고, Enable 시 MaterialPropertyBlock으로 색상을 적용한다.
/// </summary>
[DisallowMultipleComponent]
public class ToteController : MonoBehaviour
{
    [Header("상품 정보")]
    public string productName;   // 예: "Apple 1"
    public string categoryId;    // 예: "A"
    public int    shelfNumber;   // 예: 1
    public string colorName;     // 예: "빨강"
    [ColorUsage(false)] public Color toteColor    = Color.white; // 아이템 색상 (층/열별)
    [ColorUsage(false)] public Color toteBoxColor = Color.white; // Tote 박스 색상 (카테고리별)
    public int    quantity = 40; // 가상 재고

    // ── 색상 적용 ─────────────────────────────────────────────────────────────

    void Start()
    {
        // 아이템은 Tote 안에 있어 보이지 않으므로 렌더링 OFF
        // 로봇이 Tote를 집을 때 SetItemsVisible(true) 호출
        SetItemsVisible(false);
    }

    void OnEnable() { ApplyColor(); ApplyBoxColor(); }

    /// <summary>
    /// 아이템 Renderer ON/OFF.
    /// 선반 위 = false (기본), 로봇이 집을 때 = true
    /// </summary>
    public void SetItemsVisible(bool visible)
    {
        Transform ig = transform.Find("Items_Group");
        if (ig == null) return;
        foreach (var r in ig.GetComponentsInChildren<Renderer>(true))
            r.enabled = visible;
    }

    /// <summary>
    /// Items_Group 하위 아이템 Renderer에 층/열 색상 적용.
    /// </summary>
    public void ApplyColor()
    {
        if (toteColor == default) return;

        Transform itemsGroup = transform.Find("Items_Group");
        if (itemsGroup == null) return;

        var block = new MaterialPropertyBlock();
        foreach (var rend in itemsGroup.GetComponentsInChildren<Renderer>())
        {
            rend.GetPropertyBlock(block);
            block.SetColor("_BaseColor", toteColor);
            block.SetColor("_Color",     toteColor);
            rend.SetPropertyBlock(block);
        }
    }

    /// <summary>
    /// Tote 박스 자체 Renderer에 카테고리 색상 적용.
    /// Items_Group 하위는 제외.
    /// </summary>
    public void ApplyBoxColor()
    {
        if (toteBoxColor == default) return;

        var block = new MaterialPropertyBlock();
        foreach (var rend in GetComponentsInChildren<Renderer>())
        {
            // Items_Group 하위 건너뜀
            Transform t = rend.transform;
            bool skip = false;
            while (t != null && t != transform)
            {
                if (t.name == "Items_Group") { skip = true; break; }
                t = t.parent;
            }
            if (skip) continue;

            rend.GetPropertyBlock(block);
            block.SetColor("_BaseColor", toteBoxColor);
            block.SetColor("_Color",     toteBoxColor);
            rend.SetPropertyBlock(block);
        }
    }

#if UNITY_EDITOR
    /// <summary>에디터에서 값 변경 시 바로 미리보기</summary>
    void OnValidate()
    {
        if (!Application.isPlaying)
        {
            // 람다로 감싸서 오브젝트가 삭제된 경우 null 체크
            UnityEditor.EditorApplication.delayCall += () =>
            {
                if (this == null) return;
                ApplyColor();
                ApplyBoxColor();
            };
        }
    }
#endif
}
