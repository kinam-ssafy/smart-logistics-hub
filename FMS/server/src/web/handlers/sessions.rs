use sqlx::PgPool;

// TODO: 세션 관리 핸들러
//  - POST   /api/sessions              — 세션 생성
//  - PATCH  /api/sessions/{id}         — 세션 종료
//  - GET    /api/sessions              — 세션 목록
//  - GET    /api/sessions/{id}/result  — 세션 상세 결과
//  - GET    /api/sessions/compare      — 세션 간 비교

pub async fn create_session(_pool: &PgPool) {
    // 구현 예정
}

pub async fn finish_session(_pool: &PgPool, _session_id: i32) {
    // 구현 예정
}

pub async fn list_sessions(_pool: &PgPool) {
    // 구현 예정
}

pub async fn get_session_result(_pool: &PgPool, _session_id: i32) {
    // 구현 예정
}

pub async fn compare_sessions(_pool: &PgPool) {
    // 구현 예정
}
