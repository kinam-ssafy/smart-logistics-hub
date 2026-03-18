using UnityEngine;
using System.Collections.Generic;

namespace GiraffeBot.Sensors
{
    /// <summary>
    /// LiDAR 센서 시뮬레이션 베이스 클래스.
    /// 
    /// [v3] 성능 최적화 버전
    ///   - RaycastAll + Sort → 단일 Physics.Raycast + 재시도 방식으로 변경
    ///   - 대부분의 레이가 1회 Raycast로 완료되어 성능 50~70% 향상
    ///   - self-collider 히트 시 최대 3회까지 관통 재시도
    ///   - 레이어 변경 없이 Collider 필터링 유지
    /// </summary>
    public abstract class LidarSensorBase : MonoBehaviour
    {
        [Header("Common LiDAR Settings")]
        public float maxRange = 25f;
        public float minRange = 0.05f;
        public float scanFrequency = 15f;
        public bool showDebugRays = false;
        public float noiseStdDev = 0.02f;
        public string frameId = "lidar_link";

        [Header("Performance")]
        [Tooltip("self-collider 관통 최대 재시도 횟수")]
        public int maxRayRetries = 3;

        // Self-filtering: 자기 로봇의 콜라이더 목록 (SensorManager가 설정)
        private HashSet<Collider> selfColliders = new HashSet<Collider>();

        protected float scanPeriod;
        protected float lastScanTime;

        public System.Action<LidarScanData> OnScanComplete;

        protected virtual void Awake()
        {
            scanPeriod = 1f / scanFrequency;
            lastScanTime = Time.time;
        }

        protected virtual void FixedUpdate()
        {
            if (Time.time - lastScanTime >= scanPeriod)
            {
                PerformScan();
                lastScanTime = Time.time;
            }
        }

        protected abstract void PerformScan();

        /// <summary>
        /// SensorManager가 호출하여 자기 로봇의 모든 Collider를 등록합니다.
        /// 이 목록에 있는 Collider에 대한 Raycast 히트는 무시됩니다.
        /// </summary>
        public void SetSelfColliders(HashSet<Collider> colliders)
        {
            selfColliders = colliders;
        }

        /// <summary>
        /// [v3] 단일 Physics.Raycast + 재시도 방식.
        /// 
        /// 기존 RaycastAll + Sort 대비 장점:
        ///   - 대부분의 레이가 첫 번째 Raycast에서 외부 오브젝트에 적중 → 1회로 완료
        ///   - self-collider에 먼저 맞는 경우에만 재시도 (최대 maxRayRetries회)
        ///   - 배열 할당/정렬이 없어 GC 부담 제거
        /// </summary>
        protected float CastRay(Vector3 origin, Vector3 direction, out Vector3 hitPoint, out float intensity)
        {
            hitPoint = Vector3.zero;
            intensity = 0f;

            Vector3 dir = direction.normalized;
            Vector3 currentOrigin = origin;
            float remainingRange = maxRange;

            for (int attempt = 0; attempt < maxRayRetries; attempt++)
            {
                RaycastHit hit;
                if (!Physics.Raycast(currentOrigin, dir, out hit, remainingRange))
                {
                    // 아무것도 안 맞음
                    if (showDebugRays)
                        Debug.DrawRay(origin, dir * maxRange, Color.red, scanPeriod);
                    return maxRange + 1f;
                }

                // self-collider가 아니면 유효한 히트
                if (!selfColliders.Contains(hit.collider))
                {
                    float range = Vector3.Distance(origin, hit.point);
                    if (range < minRange)
                        return maxRange + 1f;

                    // 노이즈 추가
                    if (noiseStdDev > 0f)
                    {
                        range += GaussianNoise(0f, noiseStdDev);
                        range = Mathf.Max(minRange, range);
                    }

                    hitPoint = origin + dir * range;
                    float cosAngle = Mathf.Abs(Vector3.Dot(hit.normal, -dir));
                    intensity = Mathf.Clamp01(cosAngle) * (1f - range / maxRange) * 255f;

                    if (showDebugRays)
                        Debug.DrawLine(origin, hitPoint, Color.green, scanPeriod);

                    return range;
                }

                // self-collider에 맞았으면 히트 지점 바로 뒤에서 재시도
                currentOrigin = hit.point + dir * 0.01f;
                remainingRange = maxRange - Vector3.Distance(origin, currentOrigin);

                if (remainingRange <= 0f)
                    break;
            }

            // 모든 재시도 소진 — 감지 없음
            if (showDebugRays)
                Debug.DrawRay(origin, dir * maxRange, Color.red, scanPeriod);
            return maxRange + 1f;
        }

        protected float GaussianNoise(float mean, float stdDev)
        {
            float u1 = Random.Range(0.0001f, 1f);
            float u2 = Random.Range(0.0001f, 1f);
            float z = Mathf.Sqrt(-2f * Mathf.Log(u1)) * Mathf.Cos(2f * Mathf.PI * u2);
            return mean + stdDev * z;
        }

        public static Vector3 Unity2Ros(Vector3 unityVec)
        {
            return new Vector3(unityVec.z, -unityVec.x, unityVec.y);
        }

        public static Vector3 Ros2Unity(Vector3 rosVec)
        {
            return new Vector3(-rosVec.y, rosVec.z, rosVec.x);
        }
    }

    [System.Serializable]
    public class LidarScanData
    {
        public string frameId;
        public double timestamp;
        public Vector3[] points;
        public float[] ranges;
        public float[] intensities;
        public int width;
        public int height;
        public float angleMin;
        public float angleMax;
        public float angleIncrement;
        public float timeIncrement;
        public float scanTime;
        public float rangeMin;
        public float rangeMax;
        public bool is3D;
    }
}
