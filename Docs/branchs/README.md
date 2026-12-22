# branchs — 브랜치·커밋 기록

- `_template.md`: 브랜치 기록 템플릿 (병합 시 작성, 삭제 금지)
- `commits/`: 커밋마다 1개 기록 파일 (삭제 금지). 템플릿 `commits/_template.md`
- 작업 파트마다 `develop` 에서 `feature/*` 를 만들고 커밋을 나눈다. 커밋이 끝나면 `feature/*` → `develop` → `main` 으로 `--no-ff` 병합하고 `origin` 에 푸시한다. 자세한 규칙은 루트 `AGENTS.md` §4.

최근 병합: `feature/render-bg-quality` (2026-12-21, 번역 이미지 배경 덮기)
