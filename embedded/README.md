# Firmware Team Git Convention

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
