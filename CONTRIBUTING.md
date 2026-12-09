# 기여 가이드

규칙의 원본은 [AGENTS.md](AGENTS.md) 입니다. 아래는 요약이며, 충돌 시 AGENTS.md 가 우선합니다.

1. `develop` 에서 `feature/<작업명>` 브랜치를 만들어 작업합니다. (`main`, `develop` 직접 커밋 금지)
2. 커밋 메시지는 `type(scope): 한국어 요약` 형식, 본문은 한국어로 씁니다.
3. 커밋 후 `Docs/branchs/commits/` 에 커밋 기록 파일을 추가합니다.
4. 작업한 내용에 맞춰 `Docs/` 문서를 갱신합니다 (AGENTS.md §5 표 참고).
5. 제출 전 루트에서 확인합니다:
   ```powershell
   npm run lint
   npm run build
   ```
6. 병합·push 는 프로젝트 소유자의 지시에 따릅니다.
