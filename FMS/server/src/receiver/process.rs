use sqlx::PgPool;
use crate::proto::fms_v1::{CartStatus, MissionCommand};
use crate::state::FleetState;
use super::events::{action_result, state_change, mission_done};

/// 상태 수신 dispatcher
/// CartStatus를 받아 이벤트 종류별 핸들러로 분기.
pub async fn process_status(
    pool: &PgPool,
    fleet: &FleetState,
    status: &CartStatus,
) -> Option<MissionCommand> {
    // 1. 액션 결과 처리 (PICKUP_FAILED, PATH_BLOCKED)
    action_result::handle_action_result(pool, status).await;

    // 2. 상태 전환 처리 (ERROR, CHARGING)
    state_change::handle_state_change(pool, fleet, status).await;

    // 3. 미션 완료 처리 (CHARGE 노드 도착)
    mission_done::handle_mission_done(pool, fleet, status).await;

    None
}
