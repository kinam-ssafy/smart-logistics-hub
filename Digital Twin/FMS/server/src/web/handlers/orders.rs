use sqlx::PgPool;

// TODO: 주문 수신 핸들러
//  - POST /api/orders — 주문 수신 → 재고 확인 → 카트 선택 → 미션 발급
//
// 처리 흐름:
//  1. 요청 바디에서 주문 정보 파싱
//  2. orders + order_lines INSERT
//  3. 재고 확인 (totes.quantity > 0)
//  4. 카트 선택 (IDLE 상태, 배터리 충분)
//  5. sender::mission_builder로 미션 조립
//  6. missions + mission_nodes INSERT
//  7. gRPC로 MissionCommand 전송

pub async fn create_order(_pool: &PgPool) {
    // 구현 예정
}
