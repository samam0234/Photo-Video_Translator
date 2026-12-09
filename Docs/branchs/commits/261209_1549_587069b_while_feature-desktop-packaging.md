# 커밋 기록

| 항목 | 내용 |
|------|------|
| 커밋 ID | `587069b` |
| 브랜치 | `feature/desktop-packaging` |
| 작성자 | while |
| 일시 | 2026-12-09 15:49 |
| 메시지 | `feat(desktop): Electron 데스크톱 앱 패키징과 설치·제거 흐름 구현` |

## 변경 내용

- `apps/desktop/`: Electron 앱, NSIS 설치 스크립트, 빌드 스크립트
- `apps/ai-server/`: `build_exe.py`, `run_server.py`, `requirements-build.txt`
- `apps/web/next.config.ts`: standalone 빌드, 루트 `package.json`: `desktop:*` 스크립트

## 변경 이유

사용자 지시: 패키징 시작. 제거 시 AI 모델·데이터(약 12GB)는 "제거할 때 묻기"로 결정.

## 검증

- 실제 설치 → 첫 실행(팩 설치) → 번역 → 제거, 제거 시 데이터 질문의 경우별 확인 (`Docs/vaildates/2026-12-09_desktop-app.md`)
- 남은 일: 코드 서명, 앱 아이콘, NVIDIA 이외 PC 시험

## 갱신한 문서

AGENTS.md, README.md, 기획서, 인수인계, `Docs/` (Architecture, guidance, plan, trainings, find_debug, vaildates)
