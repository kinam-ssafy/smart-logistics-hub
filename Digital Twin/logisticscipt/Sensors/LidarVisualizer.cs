using UnityEngine;

namespace GiraffeBot.Sensors
{
    [RequireComponent(typeof(LidarSensorBase))]
    public class LidarVisualizer : MonoBehaviour
    {
        [Header("Visualization Settings")]
        public bool showVisualization = true;
        public float pointSize = 0.02f;
        public Color nearColor = Color.green;
        public Color farColor = Color.red;
        public int maxVisualPoints = 50000;

        private LidarSensorBase lidarSensor;
        private ParticleSystem particleSys;
        private ParticleSystem.Particle[] particles;

        private void Start()
        {
            lidarSensor = GetComponent<LidarSensorBase>();
            if (lidarSensor == null) { enabled = false; return; }
            SetupParticleSystem();
            lidarSensor.OnScanComplete += OnScanData;
        }

        private void OnDestroy()
        {
            if (lidarSensor != null)
                lidarSensor.OnScanComplete -= OnScanData;
        }

        private void SetupParticleSystem()
        {
            var go = new GameObject("LidarPointCloud");
            go.transform.SetParent(transform);
            go.transform.localPosition = Vector3.zero;
            go.transform.localRotation = Quaternion.identity;
            particleSys = go.AddComponent<ParticleSystem>();

            var main = particleSys.main;
            main.loop = false;
            main.playOnAwake = false;
            main.maxParticles = maxVisualPoints;
            main.startLifetime = 0.2f;
            main.startSpeed = 0f;
            main.startSize = pointSize;
            main.simulationSpace = ParticleSystemSimulationSpace.World;

            var emission = particleSys.emission;
            emission.enabled = false;
            var shape = particleSys.shape;
            shape.enabled = false;

            var renderer = particleSys.GetComponent<ParticleSystemRenderer>();
            renderer.material = new Material(Shader.Find("Particles/Standard Unlit"));
            renderer.renderMode = ParticleSystemRenderMode.Billboard;

            particles = new ParticleSystem.Particle[maxVisualPoints];
        }

        private void OnScanData(LidarScanData scanData)
        {
            if (!showVisualization || particleSys == null) return;
            if (scanData.points == null || scanData.points.Length == 0) return;

            int count = Mathf.Min(scanData.points.Length, maxVisualPoints);
            particleSys.Clear();

            for (int i = 0; i < count; i++)
            {
                Vector3 unityLocal = LidarSensorBase.Ros2Unity(scanData.points[i]);
                particles[i].position = transform.TransformPoint(unityLocal);
                particles[i].startSize = pointSize;
                particles[i].startLifetime = 0.2f;
                particles[i].remainingLifetime = 0.2f;
                float t = Mathf.Clamp01(scanData.ranges[i] / scanData.rangeMax);
                particles[i].startColor = Color.Lerp(nearColor, farColor, t);
            }
            particleSys.SetParticles(particles, count);
        }
    }
}
