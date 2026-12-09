# 브랜치 기록: `feature/ai-fallback-bundle`

| 항목 | 내용 |
|------|------|
| 브랜치 | `feature/ai-fallback-bundle` |
| 기준 브랜치 | `develop` |
| 기간 | 2026-12-09 ~ 2026-12-09 |
| 작성자 | while |
| 병합 | `develop` · 병합 커밋 `04fd71e` · `--no-ff` 사용 |

## 목적

온라인 → 로컬 자동 전환, 내장 Ollama, 모델·런타임 팩

## 포함 커밋

| 커밋 ID | 메시지 | 기록 파일 |
|---------|--------|-----------|
| `adbff73` | feat(ai): 온라인→로컬 자동 전환, 내장 Ollama, 모델·런타임 팩 구현 | `Docs/branchs/commits/*_adbff73_*.md` |
| `b5d7e01` | docs(commits): feature/ai-fallback-bundle 기록 추가 | (기록 파일) |

## 변경 요약

`engine.py`·`cloud_client.py`·`ollama_runtime.py`·`packs.py` 추가, 웹 전환 안내 배너

## 검증

전환(작업 중 끊김 포함)·재실행·팩 설치 후 번역 시험 (`Docs/vaildates/2026-12-09_fallback-bundle.md`)

## 남은 일 / 주의사항

실제 클라우드 API 미검증(보류)
