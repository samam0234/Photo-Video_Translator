# 커밋 기록

| 항목 | 내용 |
|------|------|
| 커밋 ID | `0d0e379` |
| 브랜치 | `feature/lang-lessons` |
| 작성자 | while |
| 일시 | 2026-12-12 03:22 |
| 메시지 | `feat(translate): 언어별 말투 규칙과 단어 뜻·문장 다듬기 2단계 번역 추가` |

## 변경 내용

- `apps/ai-server/app/lang_style.py` 신규: 언어별 말투 판별·출력 확인·번역 기준
- `apps/ai-server/app/translate.py`: 한국어 전용 규칙과 특정 문장 암기 규칙 제거, 단어 뜻 → 문장 다듬기 순서
- `Docs/Architecture/ai-server.md`, `Docs/trainings/glossary.md` 갱신

## 변경 이유

번역 말투가 한국어 존댓말/반말에만 맞춰져 있어 다른 언어에서는 어색했다. 지원 언어마다 그 언어의 말투 체계를 쓰도록 일반화했다.

## 검증

`app.translate`, `app.lang_style` import 통과. 실제 번역 품질 시험은 이 커밋에서 하지 않았다 (이전 세션의 미커밋 작업을 그대로 커밋).

## 갱신한 문서

Docs/Architecture/ai-server.md, Docs/trainings/glossary.md
