"""
좌표 변환 공식 업데이트 스크립트
올바른 Unity -> ROS 변환 공식:
  ros_x = unity_z + 65.3221664
  ros_y = -(unity_x + 148.772614)
"""

import json
import re

ROUND = 3

def new_ros_x(unity_z):
    return round(unity_z + 65.3221664, ROUND)

def new_ros_y(unity_x):
    return round(-(unity_x + 148.772614), ROUND)


# ─────────────────────────────────────────────
# 1. ros_waypoints.json
# ─────────────────────────────────────────────
WP_PATH = (
    "C:/Users/SSAFY/Desktop/pjt/S14P21A604/Digital Twin/FMS/server/data/ros_waypoints.json"
)

print("=" * 60)
print("[1] ros_waypoints.json 처리 중...")

with open(WP_PATH, "r", encoding="utf-8") as f:
    wp_data = json.load(f)

# coordinate_system 업데이트: origin_x, origin_y 삭제 / formula 교체
cs = wp_data.get("coordinate_system", {})
cs.pop("origin_x", None)
cs.pop("origin_y", None)
cs["formula"] = "ros_x = unity_z + 65.3221664, ros_y = -(unity_x + 148.772614)"
wp_data["coordinate_system"] = cs

points = wp_data["movement_points"]["points"]
samples = []

for i, pt in enumerate(points):
    old_rx = pt["ros_x"]
    old_ry = pt["ros_y"]
    new_rx = new_ros_x(pt["unity_z"])
    new_ry = new_ros_y(pt["unity_x"])
    pt["ros_x"] = new_rx
    pt["ros_y"] = new_ry
    if i < 3:
        samples.append(
            f"  id={pt['id']}  unity_x={pt['unity_x']}, unity_z={pt['unity_z']}\n"
            f"    ros_x: {old_rx} -> {new_rx}   ros_y: {old_ry} -> {new_ry}"
        )

with open(WP_PATH, "w", encoding="utf-8") as f:
    json.dump(wp_data, f, ensure_ascii=False, indent=2)

print(f"  수정 완료: {len(points)}개 포인트")
print("  [샘플 변환 결과 3개]")
for s in samples:
    print(s)


# ─────────────────────────────────────────────
# 2. ros_graph.json
# ─────────────────────────────────────────────
GRAPH_PATH = (
    "C:/Users/SSAFY/Desktop/pjt/S14P21A604/Digital Twin/FMS/server/data/ros_graph.json"
)

print()
print("=" * 60)
print("[2] ros_graph.json 처리 중...")

with open(GRAPH_PATH, "r", encoding="utf-8") as f:
    graph_data = json.load(f)

nodes = graph_data["nodes"]
samples = []

# 기존 공식 역산:
#   x_old = unity_x + 96.6  =>  unity_x = x_old - 96.6
#   y_old = unity_z + 183.0 =>  unity_z = y_old - 183.0
# 새 공식 적용:
#   x_new = unity_z + 65.3221664 = (y_old - 183.0) + 65.3221664 = y_old - 117.6778336
#   y_new = -(unity_x + 148.772614) = -((x_old - 96.6) + 148.772614) = -(x_old + 52.172614)

for i, node in enumerate(nodes):
    old_x = node["x"]
    old_y = node["y"]
    new_x = round(old_y - 117.6778336, ROUND)
    new_y = round(-(old_x + 52.172614), ROUND)
    node["x"] = new_x
    node["y"] = new_y
    if i < 3:
        samples.append(
            f"  id={node['id']}  x: {old_x} -> {new_x}   y: {old_y} -> {new_y}"
        )

with open(GRAPH_PATH, "w", encoding="utf-8") as f:
    json.dump(graph_data, f, ensure_ascii=False, indent=2)

print(f"  수정 완료: {len(nodes)}개 노드")
print("  [샘플 변환 결과 3개]")
for s in samples:
    print(s)


# ─────────────────────────────────────────────
# 3. 02_seed.sql  (shelf_slot_waypoints)
# ─────────────────────────────────────────────
SEED_PATH = (
    "C:/Users/SSAFY/Desktop/pjt/S14P21A604/Digital Twin/FMS/db/02_seed.sql"
)

print()
print("=" * 60)
print("[3] 02_seed.sql (shelf_slot_waypoints) 처리 중...")

with open(SEED_PATH, "r", encoding="utf-8") as f:
    seed_text = f.read()

# shelf_slot_waypoints INSERT 내의 각 행 패턴:
#   (<subquery>, <slot_index>, <wx>, <wz>, <ros_x>, <ros_y>),?
pattern = re.compile(
    r"(\(\(SELECT shelf_id FROM shelves WHERE unity_name = '[^']+'\),\s*\d+,\s*)"
    r"(-?[\d.]+)"   # waypoint_x
    r"(,\s*)"
    r"(-?[\d.]+)"   # waypoint_z
    r"(,\s*)"
    r"(-?[\d.]+)"   # ros_x  <-- 교체 대상
    r"(,\s*)"
    r"(-?[\d.]+)"   # ros_y  <-- 교체 대상
    r"(\))"
)

count = 0
samples = []

def replace_seed_row(m):
    global count
    wx = float(m.group(2))   # unity_x
    wz = float(m.group(4))   # unity_z
    old_rx = float(m.group(6))
    old_ry = float(m.group(8))
    new_rx = new_ros_x(wz)
    new_ry = new_ros_y(wx)
    count += 1
    if count <= 3:
        samples.append(
            f"  row {count}: wx={wx}, wz={wz}\n"
            f"    ros_x: {old_rx} -> {new_rx}   ros_y: {old_ry} -> {new_ry}"
        )
    return (
        m.group(1)
        + m.group(2)
        + m.group(3)
        + m.group(4)
        + m.group(5)
        + str(new_rx)
        + m.group(7)
        + str(new_ry)
        + m.group(9)
    )

new_seed_text = pattern.sub(replace_seed_row, seed_text)

with open(SEED_PATH, "w", encoding="utf-8") as f:
    f.write(new_seed_text)

print(f"  수정 완료: {count}개 행")
print("  [샘플 변환 결과 3개]")
for s in samples:
    print(s)


# ─────────────────────────────────────────────
# 4. 03_zones.sql  (map_zones)
# ─────────────────────────────────────────────
ZONES_PATH = (
    "C:/Users/SSAFY/Desktop/pjt/S14P21A604/Digital Twin/FMS/db/03_zones.sql"
)

print()
print("=" * 60)
print("[4] 03_zones.sql (map_zones) 처리 중...")

with open(ZONES_PATH, "r", encoding="utf-8") as f:
    zones_text = f.read()

# map_zones INSERT 각 행 패턴:
#   ('<zone_type>', '<name>', <wx>, <wz>, <ros_x>, <ros_y>)
zone_pattern = re.compile(
    r"(\('[^']+',\s*'[^']+',\s*)"
    r"(-?[\d.]+)"   # waypoint_x
    r"(,\s*)"
    r"(-?[\d.]+)"   # waypoint_z
    r"(,\s*)"
    r"(-?[\d.]+)"   # ros_x  <-- 교체 대상
    r"(,\s*)"
    r"(-?[\d.]+)"   # ros_y  <-- 교체 대상
    r"(\))"
)

z_count = 0
z_samples = []

def replace_zone_row(m):
    global z_count
    wx = float(m.group(2))   # unity_x
    wz = float(m.group(4))   # unity_z
    old_rx = float(m.group(6))
    old_ry = float(m.group(8))
    new_rx = new_ros_x(wz)
    new_ry = new_ros_y(wx)
    z_count += 1
    if z_count <= 3:
        z_samples.append(
            f"  row {z_count}: wx={wx}, wz={wz}\n"
            f"    ros_x: {old_rx} -> {new_rx}   ros_y: {old_ry} -> {new_ry}"
        )
    return (
        m.group(1)
        + m.group(2)
        + m.group(3)
        + m.group(4)
        + m.group(5)
        + str(new_rx)
        + m.group(7)
        + str(new_ry)
        + m.group(9)
    )

new_zones_text = zone_pattern.sub(replace_zone_row, zones_text)

with open(ZONES_PATH, "w", encoding="utf-8") as f:
    f.write(new_zones_text)

print(f"  수정 완료: {z_count}개 행")
print("  [샘플 변환 결과 3개]")
for s in z_samples:
    print(s)

print()
print("=" * 60)
print("모든 파일 업데이트 완료!")
