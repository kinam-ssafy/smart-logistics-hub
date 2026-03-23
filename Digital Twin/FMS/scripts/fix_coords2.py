import json
import os

JSON_PATH = os.path.join(
    os.path.dirname(__file__),
    "..", "server", "data", "ros_waypoints.json"
)

def calc_ros(unity_x, unity_z):
    ros_x = round(unity_z + 65.3221664, 3)
    ros_y = round(-(unity_x + 148.772614), 3)
    return ros_x, ros_y

def main():
    with open(JSON_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    total_fixed = 0
    first_examples = []

    # --- charging_zones.points ---
    charging_points = data.get("charging_zones", {}).get("points", [])
    for pt in charging_points:
        ux = pt["unity_x"]
        uz = pt["unity_z"]
        new_rx, new_ry = calc_ros(ux, uz)
        old_rx, old_ry = pt.get("ros_x"), pt.get("ros_y")
        if len(first_examples) < 3:
            first_examples.append({
                "section": "charging_zones.points",
                "id": pt.get("id"),
                "unity_x": ux, "unity_z": uz,
                "old_ros_x": old_rx, "old_ros_y": old_ry,
                "new_ros_x": new_rx, "new_ros_y": new_ry,
            })
        pt["ros_x"] = new_rx
        pt["ros_y"] = new_ry
        total_fixed += 1

    # --- zone_waypoints.zones ---
    zones = data.get("zone_waypoints", {}).get("zones", {})
    for zone_name, points in zones.items():
        for pt in points:
            ux = pt["unity_x"]
            uz = pt["unity_z"]
            new_rx, new_ry = calc_ros(ux, uz)
            old_rx, old_ry = pt.get("ros_x"), pt.get("ros_y")
            if len(first_examples) < 6:
                first_examples.append({
                    "section": f"zone_waypoints.zones.{zone_name}",
                    "id": pt.get("id"),
                    "unity_x": ux, "unity_z": uz,
                    "old_ros_x": old_rx, "old_ros_y": old_ry,
                    "new_ros_x": new_rx, "new_ros_y": new_ry,
                })
            pt["ros_x"] = new_rx
            pt["ros_y"] = new_ry
            total_fixed += 1

    # --- 파일 덮어쓰기 ---
    with open(JSON_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    # --- 결과 출력 ---
    print("=" * 70)
    print("수정 전후 예시")
    print("=" * 70)
    for ex in first_examples:
        print(f"\n[{ex['section']}] id={ex['id']}")
        print(f"  unity_x={ex['unity_x']}, unity_z={ex['unity_z']}")
        print(f"  이전: ros_x={ex['old_ros_x']}, ros_y={ex['old_ros_y']}")
        print(f"  이후: ros_x={ex['new_ros_x']}, ros_y={ex['new_ros_y']}")
    print()
    print("=" * 70)
    print(f"총 수정된 포인트 수: {total_fixed}개")
    print("  - charging_zones.points : {}개".format(len(charging_points)))
    zone_total = sum(len(v) for v in zones.values())
    print("  - zone_waypoints.zones  : {}개 ({} 구역)".format(zone_total, len(zones)))
    print("=" * 70)
    print(f"파일 저장 완료: {os.path.abspath(JSON_PATH)}")

if __name__ == "__main__":
    main()
