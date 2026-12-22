# 커밋 기록

| 항목 | 내용 |
|------|------|
| 커밋 ID | `15e5578` |
| 브랜치 | `feature/git-auto-merge-push` |
| 작성자 | while |
| 일시 | 2026-12-22 23:09 |
| 메시지 | `docs(git): 파트별 커밋 후 병합과 푸시를 기본 절차로 명시` |

## 변경 내용

- 작업 파트마다 `develop` 에서 `feature/*` 를 만들고 커밋을 나눈다
- 커밋이 끝나면 사용자가 다시 말하지 않아도 `feature/*` → `develop` → `main` 으로 `--no-ff` 병합한다
- 병합이 끝나면 `origin` 의 `develop`, `main`, 해당 `feature/*` 를 푸시한다
- 파일·브랜치 삭제와 force 덮어쓰기는 계속 사용자 명시적 지시가 있을 때만 한다

## 변경 이유

커밋 뒤 병합과 푸시를 매번 다시 지시하지 않아도 같은 순서로 마무리하기 위해서다.

## 검증

`AGENTS.md` §4 와 `Docs/branchs/README.md` 문구가 같은 순서를 가리키는지 확인했다.

## 갱신한 문서

AGENTS.md, Docs/README.md, Docs/branchs/README.md, Docs/branchs/_template.md
