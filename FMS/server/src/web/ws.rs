/// WebSocket 핸들러
/// 클라이언트 연결 시 broadcast 채널을 구독하여 실시간 데이터 전달.
///
/// TODO: 구현 예정
///  - WebSocket 연결 수립 (upgrade)
///  - broadcast::Receiver에서 CartStatus 수신 → JSON 직렬화 → 클라이언트 전송
///  - mission_event, order_event, alert 이벤트 브로드캐스트
///  - 연결 해제 시 정리
