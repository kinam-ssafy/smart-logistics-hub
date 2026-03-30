# FMS Git Convention

## Branch Strategy

기본 전략:
- `master`: 항상 배포 가능한 안정 브랜치
- `ros`: 로봇 시스템 통합 브랜치 (FMS, EMS, 개별 로봇 등 하위 브랜치의 기준)
- `fms`, `ems`, 개별 로봇 브랜치: `ros` 하위의 서브시스템 브랜치
- 기능/수정 작업은 모두 작업 브랜치에서 진행 후 PR로 병합

브랜치 네이밍:
- `feat/fms-<topic>`: FMS 서버 기능 개발
- `feat/cart-<topic>`: 카트 연동 기능 개발
- `fix/fms-<topic>`: FMS 서버 버그 수정
- `fix/cart-<topic>`: 카트 연동 버그 수정
- `chore/<topic>`: 빌드/설정/정리 작업
- `docs/<topic>`: 문서 작업

운영 규칙:
- `master`, `ros`에 직접 push 금지
- 모든 변경은 PR 필수 (`fms` → `ros` → `master` 순으로 병합)
- PR 병합 전 최소 1명 리뷰 승인 권장
- 빌드(`cargo build`) 통과 후 병합
- 머지 방식은 `Squash merge` 권장

## Commit Message Rule

형식:
`<type>(FMS): <summary>`

예시:
- `add(FMS): CartStatus 수신 핸들러 추가`
- `fix(FMS): MissionCommand 채널 전송 오류 수정`
- `refactor(FMS): 수신/송신 로직 파일 분리`

규칙:
- `type`은 아래 목록 중 하나만 사용
- `add`: 새로운 기능/파일 추가
- `fix`: 버그 수정
- `refactor`: 동작 변화 없는 구조 개선
- `docs`: 문서 수정
- `test`: 테스트 코드 추가/수정
- `chore`: 빌드/설정/패키지 등 기타 작업
- `(FMS)` 태그는 필수로 사용
- `summary`는 한 줄로 간결하게 작성 (권장 50자 이내)
- 마침표(`.`)는 붙이지 않음
- 커밋 메시지는 명령형으로 작성
- 커밋 본문(body)은 선택 사항이며 자유 형식으로 작성 가능

권장 예시:
- `add(FMS): gRPC ControlStream 양방향 스트리밍 구현`
- `fix(FMS): 카트 연결 종료 시 채널 누수 수정`
- `refactor(FMS): 미션 판단 로직 receiver.rs로 분리`
