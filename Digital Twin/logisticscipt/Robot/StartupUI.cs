using UnityEngine;

public class StartupUI : MonoBehaviour
{
    public RobotSpawner spawner;

    int  _count   = 1;
    bool _started = false;

    void Awake()
    {
        Cursor.lockState = CursorLockMode.None;
        Cursor.visible   = true;
    }

    void OnGUI()
    {
        if (_started) return;

        float w = 240, h = 130;
        Rect box = new Rect((Screen.width - w) * 0.5f, (Screen.height - h) * 0.5f, w, h);
        GUI.Box(box, "로봇 소환");

        float x = box.x + 20;
        float y = box.y + 30;

        GUI.Label(new Rect(x, y, 200, 25), $"로봇 수: {_count}");
        y += 25;

        _count = Mathf.RoundToInt(GUI.HorizontalSlider(new Rect(x, y, 200, 20), _count, 1, 50));
        y += 30;

        if (GUI.Button(new Rect(x + 50, y, 100, 35), "시작"))
        {
            if (spawner == null) { Debug.LogError("[StartupUI] RobotSpawner 참조 없음!"); return; }
            _started = true;   // 먼저 UI 닫기
            spawner.Spawn(_count);
        }
    }
}
