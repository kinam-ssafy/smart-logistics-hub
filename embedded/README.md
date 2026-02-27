# Firmware Team Git Convention

## Commit Message Rule

형식:
`<type>(FW): <summary> (<JIRA-번호>)`

예시:
- `add(FW): UART 초기화 시퀀스 추가 (FW-101)`
- `fix(FW): 부트 시 LED 점등 누락 수정 (FW-128)`
- `refactor(FW): 드라이버 계층 의존성 정리 (FW-146)`

규칙:
- `type`은 아래 목록 중 하나만 사용
- `add`: 새로운 기능/파일 추가
- `fix`: 버그 수정
- `refactor`: 동작 변화 없는 구조 개선
- `docs`: 문서 수정
- `test`: 테스트 코드 추가/수정
- `chore`: 빌드/설정/패키지 등 기타 작업
- `FW` 태그는 필수로 사용
- `summary`는 한 줄로 간결하게 작성 (권장 50자 이내)
- JIRA 번호는 항상 마지막 괄호에 표기
- 마침표(`.`)는 붙이지 않음
- 커밋 메시지는 명령형으로 작성

권장 예시:
- `add(FW): SPI DMA 전송 로직 추가 (FW-203)`
- `fix(FW): 버튼 디바운스 타이밍 오동작 수정 (FW-311)`
