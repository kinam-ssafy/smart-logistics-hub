use crate::proto::fms_v1::{CartStatus, MissionCommand};

/// 미션 판단 순수 함수
/// CartStatus를 받아서, 필요 시 MissionCommand를 생성하여 반환.
/// 향후 이 파일에 상태 기반 미션 할당, 에러 처리, 충전 판단 등 로직 추가.
pub fn process_status(_status: &CartStatus) -> Option<MissionCommand> {
    // TODO: 상태에 따라 MissionCommand 생성
    //  - 피킹 실패 → 휴먼 에러 구역 미션 생성
    //  - 배터리 부족 → 충전소 미션 생성
    //  - IDLE 상태 → 대기 주문에서 새 미션 배정
    None
}
