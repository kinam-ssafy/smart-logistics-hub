using UnityEngine;

/// <summary>
/// 격자 웨이포인트 부모 컴포넌트. 셀 크기·스냅 정보 보관.
/// </summary>
[AddComponentMenu("Waypoint/Waypoint Grid")]
public class WaypointGrid : MonoBehaviour
{
    public float cellW     = 2.6f;
    public float cellH     = 2.0f;
    public float snapUnit  = 0.1f;
    public Color cellColor = new(0.2f, 0.9f, 0.3f, 0.25f);
}
