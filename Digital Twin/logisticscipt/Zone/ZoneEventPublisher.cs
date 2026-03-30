using System.Collections.Generic;
using UnityEngine;
using Unity.Robotics.ROSTCPConnector;
using RosMessageTypes.Std;

namespace RobotFMS.Zone
{
    /// <summary>
    /// 씬에 하나만 배치하는 싱글톤.
    /// 씬의 모든 RobotZone 이벤트를 구독하고 ROS2로 발행합니다.
    ///
    /// ROS2 토픽: /zone_events  (std_msgs/String, JSON 포맷)
    /// 메시지 예:
    ///   {"robot_id":"robot_01","zone_type":"Error","event":"entered","zone_id":0,"zone_name":"ErrorZone_0"}
    ///   {"robot_id":"robot_01","zone_type":"PickStation","event":"entered","zone_id":2,"zone_name":"PickStation_A","category":"A"}
    ///   {"robot_id":"robot_01","zone_type":"PickStation","event":"exited","zone_id":2,"zone_name":"PickStation_A","category":"A"}
    /// </summary>
    public class ZoneEventPublisher : MonoBehaviour
    {
        public static ZoneEventPublisher Instance { get; private set; }

        [Header("ROS2")]
        public string topicName = "/zone_events";

        [Header("Debug")]
        public bool logEvents = true;

        private ROSConnection _ros;
        private readonly List<RobotZone> _registeredZones = new();

        // ── 싱글톤 ───────────────────────────────────────────────────────
        void Awake()
        {
            if (Instance != null && Instance != this)
            {
                Destroy(gameObject);
                return;
            }
            Instance = this;
        }

        // ── 초기화: 씬의 모든 Zone 자동 구독 ────────────────────────────
        void Start()
        {
            _ros = ROSConnection.GetOrCreateInstance();
            _ros.RegisterPublisher<StringMsg>(topicName);

            RegisterAllZones();
            Debug.Log($"[ZoneEventPublisher] {_registeredZones.Count}개 Zone 등록, topic: {topicName}");
        }

        void OnDestroy()
        {
            foreach (var zone in _registeredZones)
                UnsubscribeZone(zone);
        }

        // ── Zone 등록/해제 ────────────────────────────────────────────────
        public void RegisterAllZones()
        {
            var zones = FindObjectsByType<RobotZone>(
                FindObjectsInactive.Include, FindObjectsSortMode.None);
            foreach (var z in zones)
                RegisterZone(z);
        }

        public void RegisterZone(RobotZone zone)
        {
            if (_registeredZones.Contains(zone)) return;
            zone.OnRobotEntered  += OnEntered;
            zone.OnRobotResolved += OnResolved;
            zone.OnRobotExited   += OnExited;
            _registeredZones.Add(zone);
        }

        public void UnsubscribeZone(RobotZone zone)
        {
            if (zone == null) return;
            zone.OnRobotEntered  -= OnEntered;
            zone.OnRobotResolved -= OnResolved;
            zone.OnRobotExited   -= OnExited;
            _registeredZones.Remove(zone);
        }

        // ── 이벤트 핸들러 ────────────────────────────────────────────────
        void OnEntered (string robotId, RobotZone zone) => Publish(robotId, zone, "entered");
        void OnResolved(string robotId, RobotZone zone) => Publish(robotId, zone, "resolved");
        void OnExited  (string robotId, RobotZone zone) => Publish(robotId, zone, "exited");

        void Publish(string robotId, RobotZone zone, string eventType)
        {
            string catField = string.IsNullOrEmpty(zone.category)
                ? ""
                : $",\"category\":\"{zone.category}\"";

            string json = $"{{" +
                $"\"robot_id\":\"{robotId}\"," +
                $"\"zone_type\":\"{zone.zoneType}\"," +
                $"\"event\":\"{eventType}\"," +
                $"\"zone_id\":{zone.zoneId}," +
                $"\"zone_name\":\"{zone.zoneName}\"" +
                catField +
                $"}}";

            _ros.Publish(topicName, new StringMsg(json));

            if (logEvents)
                Debug.Log($"[ZoneEvent] {json}");
        }
    }
}
