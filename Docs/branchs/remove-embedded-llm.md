# 브랜치 기록: `feature/remove-embedded-llm`

| 항목 | 내용 |
|------|------|
| 브랜치 | `feature/remove-embedded-llm` |
| 기준 브랜치 | `develop` |
| 기간 | 2026-12-09 ~ 2026-12-09 |
| 작성자 | while |
| 병합 | `develop` → `main` · `--no-ff` 사용 (병합 커밋은 `git log --merges` 로 확인) |

## 목적

데스크톱 앱의 로컬 LLM 내장(배포 방식 A) 취소 — 용량(약 13GB)·사용자 PC 사양 문제 (사용자 결정)

## 포함 커밋

| 커밋 ID | 메시지 | 기록 파일 |
|---------|--------|-----------|
| `fff15da` | refactor(desktop): 로컬 LLM 내장 제거 및 모드 정의 갱신 | `Docs/branchs/commits/*_fff15da_*.md` |
| `08b9b0e` | docs(commits): fff15da 기록 추가 | (기록 파일) |

## 변경 요약

팩 도구·내장 Ollama 실행·첫 실행 팩 설치 화면 제거. 모드 재정의: 로컬·글로벌 모두 클라우드 API, 로컬은 기기 내 저장, 글로벌은 DB 저장.

## 검증

`desktop:dir` 빌드 통과, 앱 실행·종료 확인. NSIS 설치→제거와 번역 재시험은 미실시.

## 남은 일 / 주의사항

클라우드 API 연동(제공자·키·비용 한도 미정), 로컬 모드 기기 내 저장 구현, 코드 서명·아이콘
