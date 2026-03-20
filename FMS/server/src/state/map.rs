use serde::Deserialize;
use std::collections::HashMap;

/// ros_waypoints.json을 바이너리에 임베드
const RAW_JSON: &str = include_str!("../../data/ros_waypoints.json");

// ── JSON 역직렬화 구조체 ──

#[derive(Deserialize)]
struct RawRoot {
    movement_points: RawMovement,
    charging_zones: RawCharging,
    zone_waypoints: RawZoneWaypoints,
}

#[derive(Deserialize)]
struct RawMovement {
    points: Vec<RawPoint>,
}

#[derive(Deserialize)]
struct RawCharging {
    points: Vec<RawChargingPoint>,
}

#[derive(Deserialize)]
struct RawChargingPoint {
    id: i32,
    zone_name: String,
    ros_x: f64,
    ros_y: f64,
}

#[derive(Deserialize)]
struct RawZoneWaypoints {
    zones: HashMap<String, Vec<RawPoint>>,
}

#[derive(Deserialize)]
struct RawPoint {
    id: i32,
    ros_x: f64,
    ros_y: f64,
}

// ── 공개 구조체 ──

/// 맵 위의 점 하나 (ROS2 좌표)
#[derive(Debug, Clone, Copy)]
pub struct Waypoint {
    pub id: usize,
    pub x: f64,
    pub y: f64,
}

/// 충전 구역 정보
#[derive(Debug, Clone)]
pub struct ChargingZone {
    pub zone_id: i32,
    pub name: String,
    pub x: f64,
    pub y: f64,
}

/// 구역 접근 웨이포인트 그룹
#[derive(Debug, Clone)]
pub struct ZoneWaypoints {
    pub name: String,
    pub points: Vec<Waypoint>,
}

/// 서버 시작 시 메모리에 올라가는 전체 맵 데이터
/// 경로 계획(A*), 충전구역 배정 등에 사용
#[derive(Debug)]
pub struct WarehouseMap {
    /// 이동 가능 점 (movement + 충전구역 주변 통합)
    pub waypoints: Vec<Waypoint>,
    /// 충전 구역 중심점 (1~50)
    pub charging_zones: Vec<ChargingZone>,
    /// 구역별 접근 웨이포인트 (Error, Export, PickStation 등)
    pub zone_waypoints: HashMap<String, Vec<Waypoint>>,
}

impl WarehouseMap {
    /// 임베드된 JSON에서 맵 데이터 로드
    pub fn load() -> Self {
        let raw: RawRoot =
            serde_json::from_str(RAW_JSON).expect("ros_waypoints.json 파싱 실패");

        let waypoints: Vec<Waypoint> = raw
            .movement_points
            .points
            .iter()
            .enumerate()
            .map(|(i, p)| Waypoint {
                id: i,
                x: p.ros_x,
                y: p.ros_y,
            })
            .collect();

        let charging_zones: Vec<ChargingZone> = raw
            .charging_zones
            .points
            .iter()
            .map(|p| ChargingZone {
                zone_id: p.id,
                name: p.zone_name.clone(),
                x: p.ros_x,
                y: p.ros_y,
            })
            .collect();

        let zone_waypoints: HashMap<String, Vec<Waypoint>> = raw
            .zone_waypoints
            .zones
            .iter()
            .map(|(name, pts)| {
                let wps = pts
                    .iter()
                    .map(|p| Waypoint {
                        id: p.id as usize,
                        x: p.ros_x,
                        y: p.ros_y,
                    })
                    .collect();
                (name.clone(), wps)
            })
            .collect();

        eprintln!(
            "[map] 맵 로드 완료: waypoints={}, charging={}, zones={}",
            waypoints.len(),
            charging_zones.len(),
            zone_waypoints.len(),
        );

        Self {
            waypoints,
            charging_zones,
            zone_waypoints,
        }
    }
}
