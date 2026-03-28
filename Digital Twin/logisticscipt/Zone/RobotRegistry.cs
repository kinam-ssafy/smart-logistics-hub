using System.Collections.Generic;
using UnityEngine;

namespace RobotFMS.Zone
{
    /// <summary>
    /// 씬의 모든 RobotIdentifier를 등록/해제하는 정적 레지스트리.
    /// RobotZone의 XZ 폴링이 이 목록을 순회합니다.
    /// </summary>
    public static class RobotRegistry
    {
        static readonly List<RobotIdentifier> _robots = new();

        public static IReadOnlyList<RobotIdentifier> All => _robots;

        public static void Register(RobotIdentifier r)
        {
            if (!_robots.Contains(r)) _robots.Add(r);
        }

        public static void Unregister(RobotIdentifier r) => _robots.Remove(r);
    }
}
