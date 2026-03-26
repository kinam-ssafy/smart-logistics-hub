use sqlx::PgPool;
use crate::proto::fms_v1::{CartStatus, ActionResult, CartState};
use crate::state::{FmsState, CartEventLog, EventType};

/// 미션 완료 감지 및 처리
///
/// 두 가지 경로로 완료 판단:
///
/// 1. [정상] 마지막 MOVE 노드 완료 리포트
///    - last_processed_node_id == 미션 마지막 노드 (충전구역 도착 move)
///    - last_action_result == RESULT_SUCCESS
///
/// 2. [폴백] 로봇이 IDLE 상태로 전환하면서 활성 미션이 남아 있는 경우
///    - 마지막 노드 보고가 늦거나 누락된 경우 대비
///    - 이 함수는 cache.update() 전에 호출되므로 has_state_changed로 전환 감지 가능
pub async fn handle_mission_done(pool: &PgPool, fms: &FmsState, status: &CartStatus) {
    let reached_last_node =
        status.last_action_result == ActionResult::ResultSuccess as i32
        && !status.last_processed_node_id.is_empty()
        && {
            let missions = fms.missions.read().await;
            missions.get_by_cart(status.cart_id)
                .and_then(|m| m.nodes.last())
                .map(|last| last.node_id == status.last_processed_node_id)
                .unwrap_or(false)
        };

    // 폴백: IDLE 전환 시점(cache는 아직 이전 상태) + 활성 미션 있음
    let became_idle = status.state == CartState::Idle as i32
        && fms.carts.read().await
            .has_state_changed(status.cart_id, CartState::Idle as i32)
        && fms.missions.read().await.get_by_cart(status.cart_id).is_some();

    if !reached_last_node && !became_idle {
        return;
    }

    // 활성 미션 가져와서 제거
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

    let trigger = if reached_last_node { "마지막노드" } else { "IDLE전환(폴백)" };
    println!("[미션완료] cart={} mission={} (trigger={})",
        status.cart_id, mission_id, trigger);

    // 예약 테이블에서 해당 카트 예약 해제
    fms.reservations.write().await.release(status.cart_id);

    // DB 즉시 UPDATE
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
