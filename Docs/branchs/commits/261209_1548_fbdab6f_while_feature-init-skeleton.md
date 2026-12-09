# 커밋 기록

| 항목 | 내용 |
|------|------|
| 커밋 ID | `fbdab6f` |
| 브랜치 | `feature/init-skeleton` |
| 작성자 | while (Claude Opus 5.5 공동 작성) |
| 일시 | 2026-12-09 15:48 |
| 메시지 | `feat(init): 프로젝트 뼈대와 FastAPI AI 서버(로컬 gemma4:e4b) 구현` |

## 변경 내용

- 루트 규칙·필수 파일 (AGENTS.md SSOT, CLAUDE.md, README, LICENSE, CONTRIBUTING, SECURITY, .gitattributes, .gitignore), `.AI_Handover/`, `Docs/` 구조
- 기획서·인수인계 v1.3 (백엔드 분리 정책, `.AI_Handover` 표기, FastAPI AI 서버, 로컬 gemma4:e4b, 온라인 모드 보류)
- `apps/web`: Next.js 16.5 Route Handler 백엔드, 모드 가드, 게이트웨이, 작업 API(`/api/translate/*`, `/api/jobs/*`), 업로드·진행·결과 파일 화면
- `apps/ai-server`: FastAPI 작업 큐, 시간 제한 없는 Ollama 호출 + 무한 재시도, 이미지 → 번역 PNG, 영상 → SRT + 자막 MP4
- 92개 파일, 첫 커밋

## 변경 이유

- 사용자 지시: 백엔드는 Next.js 로 유지(분리는 지시 시에만), AI 서버는 FastAPI + 로컬 gemma4:e4b, 온라인 모드 보류, 번역 이미지·영상 별도 다운로드, 로컬 LLM 은 작업이 끝날 때까지 무제한 실행

## 검증

- lint / typecheck / build 통과, AI 서버 import 경고 없음
- 브라우저에서 이미지·영상 번역 완료 및 4종 파일 다운로드(206 Range 포함) 확인
- 온라인 모드 401, AI 서버 꺼짐 503, Ollama 끊김 중 재시도 후 완료 확인
- 상세: `Docs/vaildates/2026-12-09_skeleton.md`, `Docs/vaildates/2026-12-09_ai-server.md`

## 갱신한 문서

- `Docs/Architecture/` (system-overview, ai-server, backend-split-policy), `Docs/plan/roadmap.md`, `Docs/trainings/glossary.md`, `Docs/guidance/run-guide.md`, `Docs/find_debug/2026-12-09.md`, `Docs/vaildates/`, `README.md`, `AGENTS.md`
