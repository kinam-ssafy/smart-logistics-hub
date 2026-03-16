use sqlx::PgPool;
use crate::proto::fms_v1::{MissionCommand, MissionNode};

// TODO: 주문 → MissionCommand + MissionNode[] 조립
//  1. order_lines에서 item_id 목록 추출
//  2. totes 테이블에서 피킹 대상 Tote 선택 (재고 있는 것)
//  3. shelf_slot_waypoints에서 ROS2 좌표 조회
//  4. map_zones에서 DROPOFF, CHARGE 좌표 조회
//  5. 노드 순서: PICKUP → DROPOFF → CHARGE (home_zone)

pub async fn build_mission(
    _pool: &PgPool,
    _cart_id: i32,
    _order_id: i32,
) -> Option<MissionCommand> {
    // 구현 예정
    None
}
