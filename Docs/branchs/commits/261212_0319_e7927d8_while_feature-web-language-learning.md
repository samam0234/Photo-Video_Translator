# 커밋 기록

| 항목 | 내용 |
|------|------|
| 커밋 ID | `e7927d8` |
| 브랜치 | `feature/web-language-learning` |
| 작성자 | while |
| 일시 | 2026-12-12 03:19 |
| 메시지 | `feat(learn): 허용 사이트에서 언어 표현을 배워 번역에 참고하는 웹 언어 학습 추가` |

## 변경 내용

- AI 서버: `crawler.py`(안전한 페이지 읽기), `learning.py`(학습 작업), `lexicon.py`(SQLite 용어집), 번역 지시에 용어 참고, `/learn/*` API
- 웹: 운영자 화면 `/learn`, `/api/learn/*`, `admin-guard.ts`, 번역 결과에 참고 용어 수 표시
- 문서: `Docs/Architecture/web-learning.md` 신규 외

## 변경 이유

사용자 요청: 로컬 LLM 이 다른 사이트에서 쓰는 언어를 배워 추론에 쓰도록. 사용자 업로드 데이터는 학습하지 않고 기기에만 저장.

## 검증

`Docs/vaildates/2026-12-12_web-learning.md` — build·tsc 통과, 안전장치 확인, 青空文庫·JNTO 실제 학습(13개·12개), 번역 반영(lexiconUsed 2) 및 사용자 문장 미저장 확인, 화면 흐름 확인.
eslint 는 develop 에 이미 있던 Translator.tsx 오류 1건만 남음.

## 갱신한 문서

AGENTS.md, Docs/Architecture/(web-learning 신규, ai-server, system-overview), Docs/README.md, Docs/guidance/run-guide.md, Docs/plan/roadmap.md, Docs/trainings/glossary.md, Docs/find_debug/2026-12-12.md, Docs/vaildates/2026-12-12_web-learning.md
