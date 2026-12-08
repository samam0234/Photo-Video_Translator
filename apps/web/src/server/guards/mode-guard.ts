import { MODE_HEADER, type AppMode } from "@/shared/contracts";
import { ApiError } from "@/server/http/response";

/** 요청 헤더에서 모드를 읽는다. 값이 없거나 잘못되면 안전하게 local 로 본다. */
export function resolveMode(req: Request): AppMode {
  return req.headers.get(MODE_HEADER) === "online" ? "online" : "local";
}

/**
 * 온라인 모드 인증 가드 (필수·예외 없음).
 * 온라인 전용 기능(클라우드 AI, 동기화)은 로그인 세션이 확인된 경우에만 실행한다.
 *
 * TODO(Phase 3): Supabase Auth 세션 검증으로 교체.
 * 현재는 로그인 기능이 없고 온라인 모드(클라우드 API)는 작업 보류 중이므로 항상 401 로 거절한다.
 */
async function requireOnlineSession(_req: Request): Promise<void> {
  throw new ApiError(
    401,
    "UNAUTHORIZED",
    "온라인 모드(클라우드 API)는 현재 작업 보류 중입니다. 로컬 모드를 사용하세요. (로그인 기능도 Phase 3 예정)",
  );
}

export async function guardMode(req: Request): Promise<{ mode: AppMode }> {
  const mode = resolveMode(req);
  if (mode === "online") await requireOnlineSession(req);
  return { mode };
}
