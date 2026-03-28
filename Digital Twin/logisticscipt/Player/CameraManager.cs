using UnityEngine;
using UnityEngine.InputSystem;

/// <summary>
/// 숫자키로 카메라 전환.
/// 1 = 플레이어 1인칭, 2~5 = CCTV
/// </summary>
public class CameraManager : MonoBehaviour
{
    [Header("플레이어")]
    public Camera           playerCamera;
    public PlayerController playerController;

    [Header("CCTV 카메라 (인덱스 0 = 2번키, 1 = 3번키 ...)")]
    public Camera[] cctvCameras;   // CCTV 2, 3, 4, 5

    void Start()
    {
        SwitchToPlayer();
    }

    void Update()
    {
        var kb = Keyboard.current;
        if (kb == null) return;

        if (kb.digit1Key.wasPressedThisFrame) SwitchToPlayer();
        if (kb.digit2Key.wasPressedThisFrame) SwitchToCCTV(0);
        if (kb.digit3Key.wasPressedThisFrame) SwitchToCCTV(1);
        if (kb.digit4Key.wasPressedThisFrame) SwitchToCCTV(2);
        if (kb.digit5Key.wasPressedThisFrame) SwitchToCCTV(3);
    }

    void SwitchToPlayer()
    {
        SetAllCCTV(false);

        if (playerCamera   != null) playerCamera.enabled    = true;
        if (playerController != null) playerController.enabled = true;

        Cursor.lockState = CursorLockMode.Locked;
        Cursor.visible   = false;

        Debug.Log("[Camera] 1 → 플레이어 시점");
    }

    void SwitchToCCTV(int index)
    {
        if (index >= cctvCameras.Length || cctvCameras[index] == null)
        {
            Debug.LogWarning($"[Camera] CCTV {index + 2} 가 없습니다.");
            return;
        }

        SetAllCCTV(false);

        if (playerCamera   != null) playerCamera.enabled    = false;
        if (playerController != null) playerController.enabled = false;

        cctvCameras[index].enabled = true;

        Cursor.lockState = CursorLockMode.None;
        Cursor.visible   = true;

        Debug.Log($"[Camera] {index + 2} → CCTV {index + 2} 시점");
    }

    void SetAllCCTV(bool state)
    {
        foreach (var cam in cctvCameras)
            if (cam != null) cam.enabled = state;
    }
}
