using UnityEngine;
using UnityEngine.InputSystem;

/// <summary>
/// 씬 뷰 스타일 자유 카메라.
/// - 우클릭 드래그: 시점 회전
/// - 우클릭 + WASD: 이동
/// - 스크롤 휠: 전진/후진
/// - 우클릭 + Shift: 빠르게
/// </summary>
public class FreeCamera : MonoBehaviour
{
    public float moveSpeed   = 20f;
    public float fastMultiplier = 3f;
    public float sensitivity = 0.2f;
    public float scrollSpeed = 5f;

    float _yaw, _pitch;

    void Start()
    {
        var euler = transform.eulerAngles;
        _yaw   = euler.y;
        _pitch = euler.x;
    }

    void Update()
    {
        var mouse = Mouse.current;
        var kb    = Keyboard.current;
        if (mouse == null || kb == null) return;

        // 우클릭 누르는 동안 이동 + 회전
        if (mouse.rightButton.isPressed)
        {
            Cursor.lockState = CursorLockMode.Locked;
            Cursor.visible   = false;

            // 시점 회전
            Vector2 delta = mouse.delta.ReadValue();
            _yaw   += delta.x * sensitivity;
            _pitch -= delta.y * sensitivity;
            _pitch  = Mathf.Clamp(_pitch, -89f, 89f);
            transform.eulerAngles = new Vector3(_pitch, _yaw, 0f);

            // 이동
            float speed = moveSpeed * (kb.leftShiftKey.isPressed ? fastMultiplier : 1f);
            Vector3 dir = Vector3.zero;
            if (kb.wKey.isPressed) dir += transform.forward;
            if (kb.sKey.isPressed) dir -= transform.forward;
            if (kb.aKey.isPressed) dir -= transform.right;
            if (kb.dKey.isPressed) dir += transform.right;
            if (kb.eKey.isPressed) dir += Vector3.up;
            if (kb.qKey.isPressed) dir -= Vector3.up;
            transform.position += dir * (speed * Time.deltaTime);
        }
        else
        {
            Cursor.lockState = CursorLockMode.None;
            Cursor.visible   = true;
        }

        // 스크롤 휠 전진/후진
        float scroll = mouse.scroll.ReadValue().y;
        if (Mathf.Abs(scroll) > 0.01f)
            transform.position += transform.forward * (scroll * scrollSpeed * Time.deltaTime * 10f);
    }
}
