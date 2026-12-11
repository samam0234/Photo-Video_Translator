# 브랜치 기록: `feature/web-language-learning`

| 항목 | 내용 |
|------|------|
| 브랜치 | `feature/web-language-learning` |
| 기준 브랜치 | `develop` |
| 기간 | 2026-12-12 ~ 2026-12-12 |
| 작성자 | while |
| 병합 | `develop` → `main` · `--no-ff` 사용 (병합 커밋은 `git log --merges` 로 확인) |

## 목적

AI 가 허용한 사이트에서 실제로 쓰이는 언어 표현을 배워 번역(추론)에 참고하게 한다. 사용자 업로드 데이터는 학습에 쓰지 않는다.

## 포함 커밋

| 커밋 ID | 메시지 | 기록 파일 |
|---------|--------|-----------|
| `e7927d8` | feat(learn): 허용 사이트에서 언어 표현을 배워 번역에 참고하는 웹 언어 학습 추가 | `Docs/branchs/commits/*_e7927d8_*.md` |
| `9411d8d` | docs(commits): e7927d8 기록 추가 | (기록 파일) |

## 변경 요약

안전한 페이지 읽기(허용 목록·robots·SSRF 차단), 학습 작업(추출→확인→저장), SQLite 용어집, 번역 지시에 용어 참고, 운영자 화면 `/learn`, `/api/learn/*`.

## 검증

`Docs/vaildates/2026-12-12_web-learning.md` — 青空文庫·JNTO 실제 학습, 번역 반영, 사용자 문장 미저장, 화면 흐름 확인.

## 남은 일 / 주의사항

- e4b 모델 학습 품질 한계 (일부 오역) → 클라우드 연동 후 개선
- 운영자 로그인, 글로벌 DB 이전
- 별도 worktree(`D:/vscode/pvt-web-learning`)에서 작업함. `feature/lang-lessons` 와 `translate.py` 충돌 가능
