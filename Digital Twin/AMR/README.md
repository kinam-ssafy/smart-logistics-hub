# AMR Git Convention

## Branch Strategy

기본 전략:
- `master`: 항상 배포 가능한 안정 브랜치
- `ros`: 로봇 시스템 통합 브랜치 (AMR 하위 브랜치의 기준)
- 기능/수정 작업은 모두 작업 브랜치에서 진행 후 PR로 병합

브랜치 네이밍:
- `feat/nav-<topic>`: Nav2 자율주행 기능 개발
- `feat/slam-<topic>`: SLAM 매핑 기능 개발
- `feat/fms-<topic>`: FMS 연동 기능 개발
- `feat/unity-<topic>`: Unity DT 스크립트 개발
- `fix/nav-<topic>`: Nav2 자율주행 버그 수정
- `fix/slam-<topic>`: SLAM 매핑 버그 수정
- `fix/fms-<topic>`: FMS 연동 버그 수정
- `fix/unity-<topic>`: Unity DT 스크립트 버그 수정
- `chore/<topic>`: 빌드/설정/정리 작업
- `docs/<topic>`: 문서 작업

운영 규칙:
- `master`, `ros`에 직접 push 금지
- 모든 변경은 PR 필수 (`ros` → `master` 순으로 병합)
- PR 병합 전 최소 1명 리뷰 승인 권장
- 빌드(`colcon build`) 통과 후 병합
- 머지 방식은 `Squash merge` 권장

## Commit Message Rule

형식:
`<type>(AMR): <summary>`

예시:
- `add(AMR): Nav2 옴니디렉셔널 모드 파라미터 추가`
- `fix(AMR): 도착 시 360도 회전 문제 수정`
- `refactor(AMR): CmdVelSubscriber TeleportRoot 방식으로 변경`

규칙:
- `type`은 아래 목록 중 하나만 사용
- `add`: 새로운 기능/파일 추가
- `fix`: 버그 수정
- `refactor`: 동작 변화 없는 구조 개선
- `docs`: 문서 수정
- `test`: 테스트 코드 추가/수정
- `chore`: 빌드/설정/패키지 등 기타 작업
- `(AMR)` 태그는 필수로 사용
- `summary`는 한 줄로 간결하게 작성 (권장 50자 이내)
- 마침표(`.`)는 붙이지 않음
- 커밋 메시지는 명령형으로 작성
- 커밋 본문(body)은 선택 사항이며 자유 형식으로 작성 가능

권장 예시:
- `add(AMR): 커스텀 BT XML 네비게이션 트리 추가`
- `fix(AMR): footprint 크기 미반영으로 인한 벽 충돌 수정`
- `refactor(AMR): ROS2 스크립트 robotNamespace 패턴 통일`
- `docs(AMR): QUICKSTART 새 환경 세팅 가이드 작성`
- `chore(AMR): nav2_params.yaml DWB critic 파라미터 튜닝`
