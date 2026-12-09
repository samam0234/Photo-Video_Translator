# 커밋 기록

| 항목 | 내용 |
|------|------|
| 커밋 ID | `adbff73` |
| 브랜치 | `feature/ai-fallback-bundle` |
| 작성자 | while |
| 일시 | 2026-12-09 15:49 |
| 메시지 | `feat(ai): 온라인→로컬 자동 전환, 내장 Ollama, 모델·런타임 팩 구현` |

## 변경 내용

- `apps/ai-server/app/`: `engine.py`, `cloud_client.py`, `ollama_runtime.py`, `packs.py` 추가, 작업에 `mode`·`fallback` 추가
- `apps/web/src/`: `x-app-mode` 전달, 로컬 전환 안내 배너, 계약 타입 갱신

## 변경 이유

사용자 지시: 온라인 모드에서 API 가 끊기면 로컬 LLM 으로 전환, 앱에 로컬 LLM 내장(배포 방식 A).

## 검증

- 자동 전환(작업 중 API 끊김 포함), 내장 Ollama 재실행, 팩 설치 후 이미지·영상 번역 확인 (`Docs/vaildates/2026-12-09_fallback-bundle.md`)
- 커밋 전 `npm run lint`, `npm run typecheck`, Python 문법 검사 통과
- 미검증: 실제 클라우드 API (온라인 모드 작업 보류)

## 갱신한 문서

`apps/ai-server/README.md`. 나머지 `Docs/` 문서는 다음 커밋 `a4dc1f6` 에 포함.
