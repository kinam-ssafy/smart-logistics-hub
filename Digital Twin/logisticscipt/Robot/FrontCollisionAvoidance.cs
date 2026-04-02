using UnityEngine;
using Unity.Robotics.ROSTCPConnector;
using RosMessageTypes.Std;

namespace GiraffeBot.Robot
{
    /// <summary>
    /// 전방 충돌 회피: Python 노드(front_avoidance_node)가 발행하는
    /// /{ns}/front_blocked (Bool) 토픽을 구독하여 이동 차단 여부 결정.
    /// 모든 회피 로직은 Python 쪽에서 처리.
    /// </summary>
    public class FrontCollisionAvoidance : MonoBehaviour
    {
        [HideInInspector]
        public string robotNamespace = "robot_01";

        [System.NonSerialized]
        public bool isBlocked = false;

        void Start()
        {
            var ros = ROSConnection.GetOrCreateInstance();
            string topic = $"/{robotNamespace}/front_blocked";
            ros.Subscribe<BoolMsg>(topic, OnBlocked);
            Debug.Log($"[{robotNamespace}] FrontCollisionAvoidance: subscribing {topic}");
        }

        void OnBlocked(BoolMsg msg)
        {
            isBlocked = msg.data;
        }

        /// <summary>
        /// CmdVelSubscriber에서 호출. isBlocked 상태 반환.
        /// worldMoveDir는 Python 쪽에서 이미 판단하므로 무시.
        /// </summary>
        public bool CheckBlocked(Vector3 worldMoveDir)
        {
            return isBlocked;
        }
    }
}
