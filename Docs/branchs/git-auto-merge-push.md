# 브랜치 기록: `feature/git-auto-merge-push`

| 항목 | 내용 |
|------|------|
| 브랜치 | `feature/git-auto-merge-push` |
| 기준 브랜치 | `develop` |
| 기간 | 2026-12-22 ~ 2026-12-22 |
| 작성자 | while |
| 병합 | `develop` → `main` · `--no-ff` 사용 (병합 커밋은 `git log --merges` 로 확인) |

## 목적

작업 파트마다 브랜치와 커밋을 나누고, 커밋이 끝나면 다시 지시하지 않아도 `develop` → `main` 병합과 푸시까지 하도록 공유 규칙을 고친다.

## 포함 커밋

| 커밋 ID | 메시지 | 기록 파일 |
|---------|--------|-----------|
| `15e5578` | docs(git): 파트별 커밋 후 병합과 푸시를 기본 절차로 명시 | `Docs/branchs/commits/261222_2309_15e5578_while_feature-git-auto-merge-push.md` |
| `3d6db11` | docs(commits): 15e5578 기록 추가 | (기록 파일) |

## 변경 요약

`AGENTS.md` §4 에서 병합·푸시를 사용자 재지시 없이 진행하도록 바꿨다. 파일·브랜치 삭제와 force 덮어쓰기는 계속 명시적 지시가 있을 때만 한다.

## 검증

규칙 문서 문구가 커밋 → 병합 → 푸시 순서와 맞는지 확인했다.

## 남은 일 / 주의사항

`push --force`, `reset --hard` 는 사실상 금지다.
