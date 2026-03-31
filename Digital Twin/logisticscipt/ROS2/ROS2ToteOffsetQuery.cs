using UnityEngine;
using Unity.Robotics.ROSTCPConnector;
using RosMessageTypes.Std;
using System.Globalization;

namespace GiraffeBot.ROS2
{
    /// <summary>
    /// 토트 정렬용 오프셋 쿼리 응답기.
    /// tote_align_node가 "query" 발행 → 가장 가까운 토트와 슬라이드 중심의 좌우 오프셋 계산 → 응답.
    ///
    /// 설치: 로봇 루트 GameObject에 부착.
    /// slideCenter: 슬라이드 메커니즘 중심 Transform (비워두면 자동 탐색: tote_slide_left)
    /// </summary>
    public class ROS2ToteOffsetQuery : MonoBehaviour
    {
        [Header("ROS2 Topics")]
        public string queryTopic = "/robot_01/tote_offset_query";
        public string responseTopic = "/robot_01/tote_offset";

        [Header("References")]
        [Tooltip("슬라이드 중심 Transform. 비워두면 'tote_slide_left' 자동 탐색")]
        public Transform slideCenter;

        [Header("Settings")]
        [Tooltip("토트 탐색 반경 (m)")]
        public float searchRadius = 5.0f;

        [Tooltip("토트 이름 필터 (이 문자열 포함하는 오브젝트만 대상)")]
        public string toteNameFilter = "Tote";

        ROSConnection ros;

        void Start()
        {
            // 슬라이드 중심 자동 탐색
            if (slideCenter == null)
            {
                var bodies = transform.root.GetComponentsInChildren<ArticulationBody>(true);
                foreach (var ab in bodies)
                {
                    if (ab.name.Contains("tote_slide"))
                    {
                        slideCenter = ab.transform;
                        Debug.Log($"[ToteOffset] Auto-found slide: {slideCenter.name}");
                        break;
                    }
                }
                if (slideCenter == null)
                {
                    slideCenter = transform.root;
                    Debug.LogWarning("[ToteOffset] tote_slide not found, using robot root");
                }
            }

            ros = ROSConnection.GetOrCreateInstance();
            ros.Subscribe<StringMsg>(queryTopic, OnQuery);
            ros.RegisterPublisher<StringMsg>(responseTopic);

            Debug.Log($"[ToteOffset] Ready: query={queryTopic} response={responseTopic}");
        }

        void OnQuery(StringMsg msg)
        {
            if (msg.data.Trim().ToLower() != "query") return;

            var ci = CultureInfo.InvariantCulture;
            Vector3 robotCenter = transform.root.position;  // 로봇 루트 중심으로 토트 탐색
            Vector3 slidePos = slideCenter.position;         // 오프셋 계산은 슬라이드 기준

            // 씬에서 토트 검색 (Collider가 있는 오브젝트만)
            Transform nearest = null;
            float nearestDist = float.MaxValue;

            // Items_Group이 아닌 토트 본체만 대상 — 로봇 루트 중심으로 탐색
            foreach (var col in Physics.OverlapSphere(robotCenter, searchRadius))
            {
                GameObject obj = col.gameObject;
                if (!obj.name.Contains(toteNameFilter)) continue;
                // Items_Group 등 자식은 제외
                if (obj.name.Contains("Items_Group")) continue;

                float dist = Vector3.Distance(robotCenter, obj.transform.position);
                if (dist < nearestDist)
                {
                    nearestDist = dist;
                    nearest = obj.transform;
                }
            }

            if (nearest == null)
            {
                var noResult = new StringMsg
                {
                    data = "{\"found\":false,\"offset\":0.0}"
                };
                ros.Publish(responseTopic, noResult);
                Debug.LogWarning("[ToteOffset] No tote found within search radius");
                return;
            }

            // 로봇 기준 좌우 오프셋 계산
            // slideCenter.right 방향 투영 = 로봇의 좌우 방향
            Vector3 toTote = nearest.position - slidePos;
            float lateralOffset = Vector3.Dot(toTote, slideCenter.right);

            string json = "{" +
                "\"found\":true," +
                "\"offset\":" + lateralOffset.ToString("F4", ci) + "," +
                "\"distance\":" + nearestDist.ToString("F4", ci) + "," +
                "\"tote\":\"" + nearest.name + "\"" +
                "}";

            ros.Publish(responseTopic, new StringMsg { data = json });
            Debug.Log($"[ToteOffset] {nearest.name}: lateral={lateralOffset:F3}m dist={nearestDist:F2}m");
        }
    }
}
