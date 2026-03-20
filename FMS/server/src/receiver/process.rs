use sqlx::PgPool;
use crate::proto::fms_v1::{CartStatus, MissionCommand};
use crate::state::FmsState;
use super::events::{action_result, state_change, mission_done};

/// 상태 수신 dispatcher
/// CartStatus를 받아 이벤트 종류별 핸들러로 분기.
/// 이벤트 로그는 메모리 버퍼에 push (DB 기록은 세션 종료 시 일괄).
/// mission_done만 missions 테이블 즉시 UPDATE (주문 추적 필요).
pub async fn process_status(
    pool: &PgPool,
    fms: &FmsState,
    status: &CartStatus,
) -> Option<MissionCommand> {
    // 1. 상태 전환 처리 (이벤트 버퍼에 push, DB 안 씀)
    state_change::handle_state_change(fms, status).await;

    // 2. 액션 결과 처리 (이벤트 버퍼에 push)
    action_result::handle_action_result(fms, status).await;

    // 3. 미션 완료 처리 (missions DB UPDATE는 즉시, 이벤트 로그는 버퍼)
    mission_done::handle_mission_done(pool, fms, status).await;

    None
}
