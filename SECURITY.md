# 보안 정책

## 취약점 제보

공개 이슈에 올리지 말고 저장소 소유자에게 비공개로 알려 주세요 (GitHub 저장소의 *Security → Report a vulnerability* 사용 권장).
제보 시 재현 방법, 영향 범위, 가능하면 수정 제안을 포함해 주세요.

## 프로젝트 보안 원칙 (필수·예외 없음)

- AI 서비스 API 키(OpenAI, Gemini, DeepL 등)는 서버 환경변수로만 관리하며 클라이언트 번들에 포함하지 않습니다.
- `.env`, `.env.local` 등 실제 비밀 값 파일은 커밋하지 않습니다.
- 온라인 전용 기능은 인터넷 연결 + 로그인 세션 확인 후에만 실행합니다.
- 업로드 파일은 형식·크기를 서버에서 검증합니다 (`apps/web/src/server/services/translation-pipeline.ts`).
- 데스크톱(EXE) 배포 시 코드 서명을 적용합니다 (Phase 2).

## 지원 버전

정식 출시 전(0.x)으로, 최신 `main` 브랜치만 지원합니다.
