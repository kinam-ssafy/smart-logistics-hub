using UnityEngine;
using Unity.Robotics.ROSTCPConnector;
using RosMessageTypes.Sensor;
using RosMessageTypes.Std;
using RosMessageTypes.BuiltinInterfaces;

namespace GiraffeBot.ROS2
{
    /// <summary>
    /// Raycast 기반 Depth 이미지 퍼블리셔.
    /// GPU 렌더파이프라인(URP/HDRP) 무관하게 동작.
    ///
    /// 16-bit depth PNG: R=상위바이트, G=하위바이트, B=0
    ///   depth_mm = (R*256 + G) / 65535.0 * maxDepth
    ///   Python 복원: depth16 = img[:,:,2]*256 + img[:,:,1]  (BGR 순서)
    /// 한 장 캡처용 (enablePublishing=true → 캡처 → false)
    /// </summary>
    [RequireComponent(typeof(Camera))]
    public class ROS2DepthPublisher : MonoBehaviour
    {
        [Header("ROS2 Configuration")]
        public string topicName = "/robot_01/scanner_camera/depth/compressed";
        public string frameId = "scanner_camera_link";
        public float publishRateHz = 2f;
        public bool enablePublishing = false;

        [Header("Depth Settings")]
        [Tooltip("Depth 이미지 해상도")]
        public int depthWidth = 128;
        public int depthHeight = 128;
        [Tooltip("최대 측정 거리 (m). 이 값 이상은 255로 클램핑")]
        public float maxDepth = 3.0f;
        [Tooltip("Raycast에 사용할 레이어 마스크")]
        public LayerMask raycastLayers = ~0;  // 모든 레이어

        Camera cam;
        ROSConnection ros;
        Texture2D depthTexture;
        Color32[] pixels;
        float lastPublishTime;
        int publishCount;

        void Start()
        {
            cam = GetComponent<Camera>();
            if (cam == null)
            {
                Debug.LogError($"[DepthPub] No Camera on {gameObject.name}!");
                enabled = false;
                return;
            }

            ros = ROSConnection.GetOrCreateInstance();
            ros.RegisterPublisher<CompressedImageMsg>(topicName);

            depthTexture = new Texture2D(depthWidth, depthHeight, TextureFormat.RGB24, false);
            pixels = new Color32[depthWidth * depthHeight];

            Debug.Log($"[DepthPub] {gameObject.name} → {topicName} ({depthWidth}x{depthHeight}, max={maxDepth}m)");
        }

        void OnDestroy()
        {
            if (depthTexture != null)
                Destroy(depthTexture);
        }

        void LateUpdate()
        {
            if (!enablePublishing || cam == null) return;

            float period = publishRateHz > 0f ? 1f / publishRateHz : 1f;
            if (Time.time - lastPublishTime < period) return;
            lastPublishTime = Time.time;

            CaptureAndPublish();
        }

        void CaptureAndPublish()
        {
            // Raycast 기반 depth 캡처
            for (int y = 0; y < depthHeight; y++)
            {
                for (int x = 0; x < depthWidth; x++)
                {
                    float vx = (x + 0.5f) / depthWidth;
                    float vy = (y + 0.5f) / depthHeight;

                    Ray ray = cam.ViewportPointToRay(new Vector3(vx, vy, 0));

                    float depth = maxDepth;
                    if (Physics.Raycast(ray, out RaycastHit hit, maxDepth, raycastLayers))
                        depth = hit.distance;

                    // 16-bit depth: R=high byte, G=low byte, B=0
                    ushort d16 = (ushort)(Mathf.Clamp01(depth / maxDepth) * 65535f);
                    byte hi = (byte)(d16 >> 8);
                    byte lo = (byte)(d16 & 0xFF);
                    pixels[y * depthWidth + x] = new Color32(hi, lo, 0, 255);
                }
            }

            depthTexture.SetPixels32(pixels);
            depthTexture.Apply();

            byte[] pngData = depthTexture.EncodeToPNG();

            var msg = new CompressedImageMsg
            {
                header = new HeaderMsg
                {
                    stamp = GetROSTimestamp(Time.timeAsDouble),
                    frame_id = frameId
                },
                format = "png",
                data = pngData
            };

            ros.Publish(topicName, msg);

            publishCount++;
            if (publishCount <= 3)
                Debug.Log($"[DepthPub] {topicName} published #{publishCount} ({pngData.Length} bytes)");
        }

        TimeMsg GetROSTimestamp(double unityTime)
        {
            int sec = (int)unityTime;
            uint nsec = (uint)((unityTime - sec) * 1e9);
            return new TimeMsg(sec, nsec);
        }
    }
}
