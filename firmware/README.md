# Firmware Team Git Convention

## Branch Strategy

기본 전략:
- `main`: 항상 배포 가능한 안정 브랜치
- `develop`: 통합 개발 브랜치(기본 작업 기준 브랜치)
- 기능/수정 작업은 모두 작업 브랜치에서 진행 후 PR로 병합

브랜치 네이밍:
- `feat/fw-<topic>`: 펌웨어 기능 개발
- `feat/iot-<topic>`: IoT 기능 개발
- `fix/fw-<topic>`: 펌웨어 버그 수정
- `fix/iot-<topic>`: IoT 버그 수정
- `chore/<topic>`: 빌드/설정/정리 작업
- `docs/<topic>`: 문서 작업

운영 규칙:
- `main`, `develop`에 직접 push 금지
- 모든 변경은 PR 필수
- PR 병합 전 최소 1명 리뷰 승인 권장
- CI(빌드/테스트) 통과 후 병합
- 머지 방식은 `Squash merge` 권장

## Commit Message Rule

형식:
`<type>(FW|IOT): <summary>`

예시:
- `add(FW): UART 초기화 시퀀스 추가`
- `fix(IOT): MQTT 재연결 로직 수정`
- `refactor(FW): 드라이버 계층 의존성 정리`

규칙:
- `type`은 아래 목록 중 하나만 사용
- `add`: 새로운 기능/파일 추가
- `fix`: 버그 수정
- `refactor`: 동작 변화 없는 구조 개선
- `docs`: 문서 수정
- `test`: 테스트 코드 추가/수정
- `chore`: 빌드/설정/패키지 등 기타 작업
- `FW` 또는 `IOT` 태그는 필수로 사용
- `summary`는 한 줄로 간결하게 작성 (권장 50자 이내)
- 마침표(`.`)는 붙이지 않음
- 커밋 메시지는 명령형으로 작성
- 커밋 본문(body)은 선택 사항이며 자유 형식으로 작성 가능

권장 예시:
- `add(FW): SPI DMA 전송 로직 추가`
- `fix(IOT): 디바이스 연결 해제 처리 보완`

## Local Hook Setup

레포에 포함된 `commit-msg` 훅으로 커밋 메시지 형식을 로컬에서 검사합니다.

적용 방법(최초 1회):

```bash
./scripts/setup-hooks.sh
```

수동 적용:

```bash
git config core.hooksPath .githooks
```

검사 대상:
- 커밋 메시지 첫 줄이 아래 형식이어야 함
- `<type>(FW|IOT): <summary>`

## CI 기준 포매팅 (clang-format)

현재 파이프라인은 아래 파일만 포매팅 검사합니다.
- 대상 경로: `firmware/smartspeaker-fw/src`
- 대상 확장자: `.c`, `.h`
- 방식: 변경된 파일에 `clang-format -i` 적용 후 diff가 남으면 실패

사전 준비:

```bash
clang-format --version
```

CI와 동일하게 "변경된 파일만" 포매팅:

```bash
DEFAULT_BRANCH=$(git remote show origin | sed -n '/HEAD branch/s/.*: //p')
CHANGED_FILES=$(git diff --name-only origin/$DEFAULT_BRANCH...HEAD -- firmware/smartspeaker-fw/src | grep -E '\.(c|h)$' || true)

[ -z "$CHANGED_FILES" ] && echo "포맷 대상 없음" && exit 0
printf '%s\n' "$CHANGED_FILES" | xargs -r clang-format -i
git diff -- $CHANGED_FILES
```

전체 `.c/.h` 파일 일괄 포매팅:

```bash
find firmware/smartspeaker-fw/src -type f \( -name '*.c' -o -name '*.h' \) -print0 | xargs -0 clang-format -i
```
