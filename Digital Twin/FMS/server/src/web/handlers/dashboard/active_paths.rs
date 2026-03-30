use axum::{extract::State, http::StatusCode, response::IntoResponse, Json};
use serde::Serialize;

use crate::web::state::AppState;

#[derive(Serialize)]
pub struct ActiveMissionPath {
    pub cart_id: i32,
    pub mission_id: String,
    pub status: String,
    pub nodes: Vec<PathNode>,
}

#[derive(Serialize)]
pub struct PathNode {
    pub node_id: String,
    pub sequence_order: i32,
    pub target_x: f64,
    pub target_y: f64,
    pub action: String,
}

#[derive(sqlx::FromRow)]
struct Row {
    cart_id: i32,
    mission_id: String,
    status: String,
    node_id: String,
    sequence_order: i32,
    target_x: f64,
    target_y: f64,
    action: String,
}

/// GET /api/missions/active — 진행 중 미션의 경로 노드 목록
pub async fn get_active_paths(State(state): State<AppState>) -> impl IntoResponse {
    let result = sqlx::query_as::<_, Row>(
        "SELECT m.cart_id, m.mission_id, m.status, \
                n.node_id, n.sequence_order, n.target_x, n.target_y, n.action \
         FROM missions m \
         JOIN mission_nodes n ON m.mission_id = n.mission_id \
         WHERE m.status IN ('PENDING', 'IN_PROGRESS') \
           AND m.session_id = (SELECT MAX(session_id) FROM simulation_sessions) \
         ORDER BY m.cart_id, n.sequence_order",
    )
    .fetch_all(&state.pool)
    .await;

    match result {
        Ok(rows) => {
            let mut paths: Vec<ActiveMissionPath> = Vec::new();

            for row in rows {
                let node = PathNode {
                    node_id: row.node_id,
                    sequence_order: row.sequence_order,
                    target_x: row.target_x,
                    target_y: row.target_y,
                    action: row.action,
                };

                if let Some(last) = paths.last_mut() {
                    if last.mission_id == row.mission_id {
                        last.nodes.push(node);
                        continue;
                    }
                }

                paths.push(ActiveMissionPath {
                    cart_id: row.cart_id,
                    mission_id: row.mission_id,
                    status: row.status.clone(),
                    nodes: vec![node],
                });
            }

            Json(paths).into_response()
        }
        Err(e) => {
            eprintln!("get_active_paths 쿼리 실패: {e}");
            StatusCode::INTERNAL_SERVER_ERROR.into_response()
        }
    }
}
