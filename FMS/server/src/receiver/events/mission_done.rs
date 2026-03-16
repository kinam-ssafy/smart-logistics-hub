use sqlx::PgPool;
use crate::proto::fms_v1::{CartStatus, ActionResult};
use crate::state::{FmsState, CartEventLog, EventType};

/// 미션 완료 감지 및 처리
/// - last_processed_node_id가 미션의 마지막 노드이고
/// - last_action_result == RESULT_SUCCESS이면
/// → DB 즉시 UPDATE + 이벤트 버퍼 push + ActiveMissionMap에서 제거
pub async fn handle_mission_done(pool: &PgPool, fms: &FmsState, status: &CartStatus) {
    // RESULT_SUCCESS가 아니면 완료 아님
    if status.last_action_result != ActionResult::ResultSuccess as i32 {
        return;
    }

    let last_node_id = &status.last_processed_node_id;
    if last_node_id.is_empty() {
        return;
    }

    // 활성 미션에서 마지막 노드 확인
    let is_last_node = {
        let missions = fms.missions.read().await;
        let mission = match missions.get_by_cart(status.cart_id) {
            Some(m) => m,
            None => return,
        };

        let last = match mission.nodes.last() {
            Some(n) => n,
            None => return,
        };

        last.node_id == *last_node_id
    };

    if !is_last_node {
        return;
    }

    // 미션 완료 — ActiveMissionMap에서 제거
    let mission_id = {
        let mut missions = fms.missions.write().await;
        match missions.get_by_cart(status.cart_id) {
            Some(m) => {
                let id = m.mission_id.clone();
                missions.complete(&id);
                id
            }
            None => return,
        }
    };

    // DB 즉시 UPDATE (missions 상태 변경은 즉시 — 주문 추적용)
    if let Err(e) = sqlx::query(
        "UPDATE missions SET status = 'COMPLETED', completed_at = NOW() WHERE mission_id = $1"
    )
    .bind(&mission_id)
    .execute(pool)
    .await
    {
        eprintln!("미션 완료 DB UPDATE 실패: {}", e);
    }

    // 이벤트 버퍼 push
    let mut event = CartEventLog::from_status(status, EventType::MissionComplete);
    event.current_mission_id = mission_id;
    fms.push_event(event).await;
}
