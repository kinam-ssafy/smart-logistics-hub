using UnityEngine;
using UnityEngine.InputSystem;

/// <summary>
/// 창고 탐색용 1인칭 플레이어 컨트롤러 (New Input System).
/// WASD 이동 / 마우스 시점 / Space 점프 / Shift 빠르게
/// </summary>
[RequireComponent(typeof(CharacterController))]
public class PlayerController : MonoBehaviour
{
    [Header("이동")]
    public float walkSpeed  = 5f;
    public float runSpeed   = 12f;
    public float jumpHeight = 1.5f;
    public float gravity    = -20f;

    [Header("시점")]
    public float mouseSensitivity = 0.2f;
    [Tooltip("카메라 오브젝트 (자식으로 넣어두세요)")]
    public Transform cameraTransform;

    CharacterController _cc;
    Vector3 _velocity;
    float   _xRotation;
    bool    _cursorLocked = true;

    void Awake()
    {
        _cc = GetComponent<CharacterController>();
        if (cameraTransform == null)
            cameraTransform = Camera.main?.transform;
        LockCursor(true);
    }

    void Update()
    {
        HandleCursor();
        if (_cursorLocked)
        {
            Look();
            Move();
        }
    }

    void Look()
    {
        Vector2 delta = Mouse.current.delta.ReadValue();

        _xRotation -= delta.y * mouseSensitivity;
        _xRotation  = Mathf.Clamp(_xRotation, -80f, 80f);

        cameraTransform.localRotation = Quaternion.Euler(_xRotation, 0f, 0f);
        transform.Rotate(Vector3.up * delta.x * mouseSensitivity);
    }

    void Move()
    {
        bool grounded = _cc.isGrounded;
        if (grounded && _velocity.y < 0f)
            _velocity.y = -2f;

        var kb = Keyboard.current;
        float h = (kb.dKey.isPressed ? 1f : 0f) - (kb.aKey.isPressed ? 1f : 0f);
        float v = (kb.wKey.isPressed ? 1f : 0f) - (kb.sKey.isPressed ? 1f : 0f);
        bool  running = kb.leftShiftKey.isPressed;

        Vector3 move = transform.right * h + transform.forward * v;
        if (move.magnitude > 1f) move.Normalize();

        float speed = running ? runSpeed : walkSpeed;
        _cc.Move(move * (speed * Time.deltaTime));

        if (kb.spaceKey.wasPressedThisFrame && grounded)
            _velocity.y = Mathf.Sqrt(jumpHeight * -2f * gravity);

        _velocity.y += gravity * Time.deltaTime;
        _cc.Move(_velocity * Time.deltaTime);
    }

    void HandleCursor()
    {
        if (Keyboard.current.escapeKey.wasPressedThisFrame)
            LockCursor(false);
        else if (Mouse.current.leftButton.wasPressedThisFrame && !_cursorLocked)
            LockCursor(true);
    }

    void LockCursor(bool locked)
    {
        _cursorLocked    = locked;
        Cursor.lockState = locked ? CursorLockMode.Locked : CursorLockMode.None;
        Cursor.visible   = !locked;
    }
}
