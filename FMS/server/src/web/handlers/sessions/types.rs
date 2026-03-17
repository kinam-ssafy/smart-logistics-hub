use chrono::NaiveDateTime;
use serde::{Deserialize, Serialize};
use serde_json::Value;

#[derive(Serialize, sqlx::FromRow)]
pub struct SessionRow {
    pub session_id: i32,
    pub name: String,
    pub description: Option<String>,
    pub params: Value,
    pub result_summary: Option<Value>,
    pub status: String,
    pub started_at: NaiveDateTime,
    pub finished_at: Option<NaiveDateTime>,
}

#[derive(Serialize)]
pub struct OrderStats {
    pub total: i64,
    pub fulfilled: i64,
    pub cancelled: i64,
    pub avg_fulfillment_secs: Option<f64>,
}

#[derive(Serialize)]
pub struct MissionStats {
    pub total: i64,
    pub completed: i64,
    pub failed: i64,
    pub avg_duration_secs: Option<f64>,
}

#[derive(Serialize)]
pub struct SessionResult {
    #[serde(flatten)]
    pub session: SessionRow,
    pub orders: OrderStats,
    pub missions: MissionStats,
    pub total_events: i64,
}

#[derive(Serialize)]
pub struct SessionCompareRow {
    pub session_id: i32,
    pub name: String,
    pub status: String,
    pub started_at: NaiveDateTime,
    pub finished_at: Option<NaiveDateTime>,
    pub orders: OrderStats,
    pub missions: MissionStats,
    pub total_events: i64,
}

#[derive(Deserialize)]
pub struct CompareQuery {
    /// 콤마 구분 세션 ID 목록. 예) ?ids=1,2,3
    pub ids: String,
}
