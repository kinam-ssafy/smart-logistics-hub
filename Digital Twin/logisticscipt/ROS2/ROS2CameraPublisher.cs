using UnityEngine;
using Unity.Robotics.ROSTCPConnector;
using RosMessageTypes.Sensor;
using RosMessageTypes.Std;
using RosMessageTypes.BuiltinInterfaces;

namespace GiraffeBot.ROS2
{
    /// <summary>
    /// Unity Camera → ROS2 sensor_msgs/CompressedImage 퍼블리셔.
    /// 카메라를 RenderTexture로 렌더링 → JPEG 인코딩 → ROS2 토픽 발행.
    /// Attach to: Camera_Gripper, Camera_Scanner 등 카메라 GameObject.
    /// </summary>
    [RequireComponent(typeof(Camera))]
    public class ROS2CameraPublisher : MonoBehaviour
    {
        [Header("ROS2 Configuration")]
        public string topicName = "/robot_01/camera/image/compressed";
        public string frameId = "camera_link";
        public float publishRateHz = 10f;
        public bool enablePublishing = true;

        [Header("Image Settings")]
        [Tooltip("출력 해상도 가로")]
        public int imageWidth = 256;
        [Tooltip("출력 해상도 세로")]
        public int imageHeight = 256;
        [Tooltip("JPEG 품질 (1-100)")]
        [Range(1, 100)]
        public int jpegQuality = 75;

        Camera cam;
        ROSConnection ros;
        RenderTexture renderTexture;
        Texture2D readTexture;
        float lastPublishTime;

        /// <summary>마지막 이미지 발행 시각 (Time.time). InferenceManager 레이턴시 측정용.</summary>
        public float LastPublishTime { get; private set; }

        void Start()
        {
            cam = GetComponent<Camera>();
            if (cam == null)
            {
                Debug.LogError($"[ROS2CameraPublisher] No Camera on {gameObject.name}!");
                enabled = false;
                return;
            }

            // RenderTexture 생성 (카메라에 영구 할당하지 않음 → Display 출력 유지)
            renderTexture = new RenderTexture(imageWidth, imageHeight, 24, RenderTextureFormat.ARGB32);
            renderTexture.Create();

            // 픽셀 읽기용 Texture2D
            readTexture = new Texture2D(imageWidth, imageHeight, TextureFormat.RGB24, false);

            ros = ROSConnection.GetOrCreateInstance();
            ros.RegisterPublisher<CompressedImageMsg>(topicName);

            Debug.Log($"[ROS2CameraPublisher] {gameObject.name} → {topicName} ({imageWidth}x{imageHeight} @ {publishRateHz}Hz)");
        }

        void OnDestroy()
        {
            if (renderTexture != null)
            {
                renderTexture.Release();
                Destroy(renderTexture);
            }
            if (readTexture != null)
                Destroy(readTexture);
        }

        private int publishCount = 0;

        void LateUpdate()
        {
            if (!enablePublishing) return;
            float period = publishRateHz > 0f ? 1f / publishRateHz : 0f;
            if (Time.time - lastPublishTime < period) return;
            lastPublishTime = Time.time;
            LastPublishTime = Time.time;

            try
            {
                PublishImage();
                publishCount++;
                if (publishCount <= 3 || publishCount % 100 == 0)
                    Debug.Log($"[ROS2CameraPublisher] {topicName} published #{publishCount}");
            }
            catch (System.Exception ex)
            {
                Debug.LogError($"[ROS2CameraPublisher] PublishImage EXCEPTION on {topicName}: {ex}");
            }
        }

        void PublishImage()
        {
            // 카메라를 임시로 RT에 렌더링 → Display 출력은 유지됨
            var prevTarget = cam.targetTexture;
            cam.targetTexture = renderTexture;
            cam.Render();
            cam.targetTexture = prevTarget;

            // RenderTexture에서 픽셀 읽기
            RenderTexture prev = RenderTexture.active;
            RenderTexture.active = renderTexture;
            readTexture.ReadPixels(new Rect(0, 0, imageWidth, imageHeight), 0, 0, false);
            readTexture.Apply();
            RenderTexture.active = prev;

            // JPEG 인코딩
            byte[] jpegData = readTexture.EncodeToJPG(jpegQuality);

            // ROS2 메시지 발행
            var msg = new CompressedImageMsg
            {
                header = new HeaderMsg
                {
                    stamp = GetROSTimestamp(Time.timeAsDouble),
                    frame_id = frameId
                },
                format = "jpeg",
                data = jpegData
            };

            ros.Publish(topicName, msg);
        }

        TimeMsg GetROSTimestamp(double unityTime)
        {
            int sec = (int)unityTime;
            uint nsec = (uint)((unityTime - sec) * 1e9);
            return new TimeMsg(sec, (uint)nsec);
        }
    }
}
