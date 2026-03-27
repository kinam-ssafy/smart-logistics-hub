using UnityEngine;
using System.Collections.Generic;

namespace GiraffeBot.Sensors
{
    public class Lidar3D_OusterOS1 : LidarSensorBase
    {
        [Header("Ouster OS1-32 Configuration")]
        public int verticalChannels = 32;
        public float verticalFOV = 45f;
        public float verticalAngleMin = 0f;
        public float verticalAngleMax = 45f;
        public float horizontalFOV = 360f;
        public float horizontalResolution = 2.0f;

        private float[] verticalAngles;
        private int horizontalSteps;

        protected override void Awake()
        {
            maxRange = 40f;
            minRange = 0.3f;
            scanFrequency = 10f;
            noiseStdDev = 0.01f;
            base.Awake();
            InitializeScanPattern();
        }

        private void InitializeScanPattern()
        {
            verticalAngles = new float[verticalChannels];
            float vertStep = verticalFOV / (verticalChannels - 1);
            for (int i = 0; i < verticalChannels; i++)
                verticalAngles[i] = verticalAngleMin + i * vertStep;

            horizontalSteps = Mathf.CeilToInt(horizontalFOV / horizontalResolution);

            Debug.Log($"[Lidar3D_OusterOS1] {gameObject.name}: {verticalChannels}ch x {horizontalSteps}h = " +
                      $"{verticalChannels * horizontalSteps} pts/scan @ {scanFrequency}Hz");
        }

        protected override void PerformScan()
        {
            List<Vector3> validPoints = new List<Vector3>();
            List<float> validRanges = new List<float>();
            List<float> validIntensities = new List<float>();

            Vector3 sensorOrigin = transform.position;
            float hStartAngle = -horizontalFOV / 2f;

            for (int h = 0; h < horizontalSteps; h++)
            {
                float hAngle = hStartAngle + h * horizontalResolution;
                for (int v = 0; v < verticalChannels; v++)
                {
                    float vAngle = verticalAngles[v];
                    Vector3 localDir = Quaternion.Euler(-vAngle, hAngle, 0f) * Vector3.forward;
                    Vector3 worldDir = transform.TransformDirection(localDir);

                    Vector3 hitPoint;
                    float intensity;
                    float range = CastRay(sensorOrigin, worldDir, out hitPoint, out intensity);

                    if (range <= maxRange && range >= minRange)
                    {
                        Vector3 localHit = transform.InverseTransformPoint(hitPoint);
                        validPoints.Add(Unity2Ros(localHit));
                        validRanges.Add(range);
                        validIntensities.Add(intensity);
                    }
                }
            }

            LidarScanData scanData = new LidarScanData
            {
                frameId = string.IsNullOrEmpty(frameId) ? gameObject.name : frameId,
                timestamp = Time.timeAsDouble,
                points = validPoints.ToArray(),
                ranges = validRanges.ToArray(),
                intensities = validIntensities.ToArray(),
                width = validPoints.Count,
                height = 1,
                angleMin = -horizontalFOV / 2f * Mathf.Deg2Rad,
                angleMax = horizontalFOV / 2f * Mathf.Deg2Rad,
                angleIncrement = horizontalResolution * Mathf.Deg2Rad,
                timeIncrement = (1f / scanFrequency) / horizontalSteps,
                scanTime = 1f / scanFrequency,
                rangeMin = minRange,
                rangeMax = maxRange,
                is3D = true
            };

            OnScanComplete?.Invoke(scanData);
        }

#if UNITY_EDITOR
        private void OnDrawGizmosSelected()
        {
            if (verticalAngles == null) return;
            Gizmos.color = new Color(0f, 1f, 0f, 0.1f);
            for (int h = 0; h < 360; h += 30)
                for (int v = 0; v < verticalChannels; v += 4)
                {
                    Vector3 localDir = Quaternion.Euler(-verticalAngles[v], h - 180f, 0f) * Vector3.forward;
                    Gizmos.DrawRay(transform.position, transform.TransformDirection(localDir) * 5f);
                }
        }
#endif
    }
}
