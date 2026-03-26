use axum::{extract::State, http::StatusCode, Json};
use serde::{Deserialize, Serialize};
use sqlx::Row;

use crate::web::state::AppState;

/// POST /api/tts — 음성 큐에 텍스트 추가 + DB 저장
pub async fn post_tts(
    State(state): State<AppState>,
    Json(body): Json<VoiceInput>,
) -> Result<Json<serde_json::Value>, StatusCode> {
    let text = body.text.trim().to_string();
    if text.is_empty() {
        return Err(StatusCode::BAD_REQUEST);
    }

    // DB 저장 (실패해도 큐 추가는 진행)
    if let Err(e) = sqlx::query(
        "INSERT INTO voice_logs (text, source) VALUES ($1, 'tts')",
    )
    .bind(&text)
    .execute(&state.pool)
    .await
    {
        eprintln!("tts voice_log 저장 실패: {e}");
    }

    // in-memory 큐에 추가
    state.tts_queue.lock().await.push_back(text.clone());

    Ok(Json(serde_json::json!({ "queued": text })))
}

/// GET /api/tts/pending — 큐에 쌓인 텍스트 모두 드레인 (라즈베리 파이 폴링용)
pub async fn get_tts_pending(
    State(state): State<AppState>,
) -> Json<Vec<String>> {
    let mut queue = state.tts_queue.lock().await;
    let items: Vec<String> = queue.drain(..).collect();
    Json(items)
}

#[derive(Deserialize)]
pub struct VoiceInput {
    pub text: String,
}

#[derive(Serialize)]
pub struct VoiceLog {
    pub id: i32,
    pub text: String,
    pub source: String,
    pub created_at: String,
}

/// POST /api/voice — 음성 텍스트 저장
pub async fn post_voice(
    State(state): State<AppState>,
    Json(body): Json<VoiceInput>,
) -> Result<Json<VoiceLog>, StatusCode> {
    let row = sqlx::query(
        "INSERT INTO voice_logs (text, source) VALUES ($1, 'stt') RETURNING id, text, source, created_at::text",
    )
    .bind(&body.text)
    .fetch_one(&state.pool)
    .await
    .map_err(|e| {
        eprintln!("voice insert 실패: {e}");
        StatusCode::INTERNAL_SERVER_ERROR
    })?;

    Ok(Json(VoiceLog {
        id: row.get("id"),
        text: row.get("text"),
        source: row.get("source"),
        created_at: row.get("created_at"),
    }))
}

/// GET /api/voice/logs — 최근 음성 로그 조회 (최대 50건)
pub async fn get_voice_logs(
    State(state): State<AppState>,
) -> Result<Json<Vec<VoiceLog>>, StatusCode> {
    let rows = sqlx::query(
        "SELECT id, text, source, created_at::text FROM voice_logs ORDER BY created_at DESC LIMIT 50",
    )
    .fetch_all(&state.pool)
    .await
    .map_err(|e| {
        eprintln!("voice logs 조회 실패: {e}");
        StatusCode::INTERNAL_SERVER_ERROR
    })?;

    let logs: Vec<VoiceLog> = rows
        .iter()
        .map(|r| VoiceLog {
            id: r.get("id"),
            text: r.get("text"),
            source: r.get("source"),
            created_at: r.get("created_at"),
        })
        .collect();

    Ok(Json(logs))
}
