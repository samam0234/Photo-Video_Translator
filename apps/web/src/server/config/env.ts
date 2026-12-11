/**
 * 서버 전용 환경 설정. 클라이언트 컴포넌트에서 import 하지 않는다.
 * API 키 등 비밀 값은 여기(서버)에서만 읽는다. (NEXT_PUBLIC_ 접두사 사용 금지)
 */
export const serverEnv = {
  /**
   * 분리된 메인 백엔드(Nest.js / Spring Boot) 주소.
   * 비어 있으면 Next.js 내부에서 직접 처리한다(현재 기본).
   * 값이 있으면 Next.js 는 얇은 BFF 로서 요청을 그대로 전달(프록시)한다.
   */
  mainBackendUrl: process.env.MAIN_BACKEND_URL?.trim() || null,
  /** FastAPI AI 서버 주소 (apps/ai-server). 로컬 모드의 모든 AI 처리를 담당. */
  aiServerUrl: (process.env.AI_SERVER_URL?.trim() || "http://127.0.0.1:8000").replace(/\/$/, ""),
  appVersion: process.env.npm_package_version ?? "0.1.0",
  /**
   * 웹 언어 학습(운영자 화면 /learn) 관리 토큰. 설정하면 요청 헤더 x-admin-token 이 같아야 한다.
   * 비어 있으면 개발 서버(npm run dev)에서만 열리고, 프로덕션에서는 막힌다.
   */
  learnAdminToken: process.env.LEARN_ADMIN_TOKEN?.trim() || null,
  isProduction: process.env.NODE_ENV === "production",
};

export const backendKind: "internal" | "external" = serverEnv.mainBackendUrl
  ? "external"
  : "internal";
