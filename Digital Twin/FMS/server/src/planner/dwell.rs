/// 층별 기본 시간 (초) — 1개 집었을 때 기준
/// 암 이동(층별 고정) + 물체 잡기(10초) 포함
const FLOOR_BASE: [u32; 5] = [30, 32, 34, 36, 38]; // 1층~5층

/// 물체 1개 추가당 소요 시간 (초)
const GRAB_PER_ITEM: u32 = 10;

/// 피킹 체류 시간 (초) — 특정 층에서 count개 집을 때
/// 기본 시간(1개 포함) + 추가 개수 × 10초
pub fn pickup_dwell(floor: u32, count: u32) -> u32 {
    let base = match floor {
        1..=5 => FLOOR_BASE[(floor - 1) as usize],
        _ => FLOOR_BASE[2], // fallback: 3층 기준
    };
    base + GRAB_PER_ITEM * count.saturating_sub(1)
}

/// 드롭오프(Export) 체류 시간 (초)
pub const DROPOFF_DWELL: u32 = 5;

/// 에러 처리 대기 시간 (초) — 사람 개입 대기 추정치
pub const ERROR_DWELL: u32 = 60;

/// 충전 도킹 시간 (초) — 충전 시작까지 위치 정렬
pub const CHARGE_DOCK_DWELL: u32 = 3;
