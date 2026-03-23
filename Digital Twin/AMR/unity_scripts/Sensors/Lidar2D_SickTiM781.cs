using UnityEngine;
using System.Collections.Generic;

namespace GiraffeBot.Sensors
{
    public class Lidar2D_SickTiM781 : LidarSensorBase
    {
        [Header("SICK TiM781 Configuration")]
        public float scanAngle = 270f;
        public float angularResolution = 0.33f;
        public float systematicError = 0.01f;
        public float scanPlaneHeight = 0f;

        [Header("Scan Orientation")]
        public ScanPlane scanPlane = ScanPlane.XZ_Horizontal;

        public enum ScanPlane
        {
            XZ_Horizontal,
            XY_Vertical
        }

        private int numRays;
        private float _angleMin;
        private float _angleMax;
        private float _angleInc;
        private float[] cachedRanges;
        private float[] cachedIntensities;

        protected override void Awake()
        {
            maxRange = 25f;
            minRange = 0.05f;
            scanFrequency = 15f;
            noiseStdDev = 0.005f;
            base.Awake();
            InitializeScanPattern();
        }

        private void InitializeScanPattern()
        {
            numRays = Mathf.CeilToInt(scanAngle / angularResolution);
            _angleMin = -scanAngle / 2f * Mathf.Deg2Rad;
            _angleMax = scanAngle / 2f * Mathf.Deg2Rad;
            _angleInc = angularResolution * Mathf.Deg2Rad;
            cachedRanges = new float[numRays];
            cachedIntensities = new float[numRays];

            Debug.Log($"[Lidar2D_SickTiM781] {gameObject.name}: {numRays} rays, " +
                      $"{scanAngle}° FOV, {angularResolution}° res, {scanFrequency}Hz");
        }

        // GC-free: 사전 할당 리스트 재사용
        private List<Vector3> _validPoints = new List<Vector3>(1024);

        protected override void PerformScan()
        {
            _validPoints.Clear();
            Vector3 sensorOrigin = transform.position;
            if (scanPlaneHeight != 0f)
                sensorOrigin += transform.up * scanPlaneHeight;

            float startAngle = -scanAngle / 2f;

            for (int i = 0; i < numRays; i++)
            {
                float angle = startAngle + i * angularResolution;
                Vector3 localDir;
                if (scanPlane == ScanPlane.XZ_Horizontal)
                    localDir = Quaternion.Euler(0f, angle, 0f) * Vector3.forward;
                else
                    localDir = Quaternion.Euler(angle, 0f, 0f) * Vector3.forward;

                Vector3 worldDir = transform.TransformDirection(localDir);
                Vector3 hitPoint;
                float intensity;
                float range = CastRay(sensorOrigin, worldDir, out hitPoint, out intensity);

                if (range <= maxRange && range >= minRange && systematicError > 0f)
                {
                    float sysErr = Random.Range(-systematicError, systematicError);
                    range = Mathf.Clamp(range + sysErr, minRange, maxRange);
                }

                if (range <= maxRange && range >= minRange)
                {
                    cachedRanges[i] = range;
                    cachedIntensities[i] = intensity;
                    Vector3 localHit = transform.InverseTransformPoint(
                        sensorOrigin + worldDir.normalized * range);
                    _validPoints.Add(Unity2Ros(localHit));
                }
                else
                {
                    cachedRanges[i] = float.PositiveInfinity;
                    cachedIntensities[i] = 0f;
                }
            }

            // ── ROS LaserScan 규약: 반시계 방향 (좌측이 angle_min) ──
            // Unity Y축 회전은 시계 방향이 양수이므로,
            // ranges/intensities 배열을 반전해야 ROS 규약에 맞음
            System.Array.Reverse(cachedRanges);
            System.Array.Reverse(cachedIntensities);

            LidarScanData scanData = new LidarScanData
            {
                frameId = string.IsNullOrEmpty(frameId) ? gameObject.name : frameId,
                timestamp = Time.timeAsDouble,
                points = _validPoints.ToArray(),
                ranges = (float[])cachedRanges.Clone(),
                intensities = (float[])cachedIntensities.Clone(),
                width = numRays,
                height = 1,
                angleMin = _angleMin,
                angleMax = _angleMax,
                angleIncrement = _angleInc,
                timeIncrement = (1f / scanFrequency) / numRays,
                scanTime = 1f / scanFrequency,
                rangeMin = minRange,
                rangeMax = maxRange,
                is3D = false
            };

            OnScanComplete?.Invoke(scanData);
        }

        public float[] GetLatestRanges() { return cachedRanges; }
        public float[] GetLatestIntensities() { return cachedIntensities; }

#if UNITY_EDITOR
        private void OnDrawGizmosSelected()
        {
            float displayRange = 3f;
            float halfAngle = scanAngle / 2f;
            Gizmos.color = new Color(1f, 0.5f, 0f, 0.3f);
            Vector3 leftDir = transform.TransformDirection(Quaternion.Euler(0f, -halfAngle, 0f) * Vector3.forward);
            Vector3 rightDir = transform.TransformDirection(Quaternion.Euler(0f, halfAngle, 0f) * Vector3.forward);
            Gizmos.DrawRay(transform.position, leftDir * displayRange);
            Gizmos.DrawRay(transform.position, rightDir * displayRange);

            Gizmos.color = new Color(1f, 0.5f, 0f, 0.1f);
            Vector3 prevPoint = transform.position + leftDir * displayRange;
            for (float a = -halfAngle; a <= halfAngle; a += 5f)
            {
                Vector3 dir = transform.TransformDirection(Quaternion.Euler(0f, a, 0f) * Vector3.forward);
                Vector3 point = transform.position + dir * displayRange;
                Gizmos.DrawLine(prevPoint, point);
                prevPoint = point;
            }
        }
#endif
    }
}