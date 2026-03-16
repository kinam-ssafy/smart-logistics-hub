// REST API 라우트 정의
//
// TODO: 구현 예정 (api.md 명세 기준)
//
// 실시간 대시보드:
//  - GET /api/dashboard/orders    — 주문 현황 집계
//  - GET /api/dashboard/missions  — 미션 현황 집계
//  - GET /api/dashboard/carts     — 로봇 현황
//  - GET /api/dashboard/inventory — 재고 현황
//
// 주문 수신 (미션 스케줄링 트리거):
//  - POST /api/orders — 주문 수신 → 재고 확인 → 카트 선택 → 미션 발급
//
// 세션 관리:
//  - POST   /api/sessions              — 세션 생성
//  - PATCH  /api/sessions/{id}         — 세션 종료
//  - GET    /api/sessions              — 세션 목록
//  - GET    /api/sessions/{id}/result  — 세션 상세 결과
//  - GET    /api/sessions/compare      — 세션 간 비교
