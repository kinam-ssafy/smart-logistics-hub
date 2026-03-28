using UnityEngine;

/// <summary>
/// 격자 웨이포인트 셀. SceneView에서 Gizmo로 시각화.
/// </summary>
[AddComponentMenu("Waypoint/Waypoint Cell")]
public class WaypointCell : MonoBehaviour
{
    public int nodeId;
    public int col;
    public int row;

    void OnDrawGizmos()
    {
        var grid = GetComponentInParent<WaypointGrid>();
        float w = grid != null ? grid.cellW : 2.6f;
        float h = grid != null ? grid.cellH : 2.0f;

        Gizmos.color = grid != null ? grid.cellColor : new Color(0.2f, 0.9f, 0.3f, 0.25f);
        Vector3 pos = transform.position + Vector3.up * 0.02f;
        Gizmos.DrawCube(pos, new Vector3(w * 0.95f, 0.02f, h * 0.95f));

        Gizmos.color = new Color(0.3f, 1f, 0.4f, 0.7f);
        Gizmos.DrawWireCube(pos, new Vector3(w * 0.95f, 0.02f, h * 0.95f));
    }
}
