import type { HealthInfo } from "@/shared/contracts";
import { backendKind, serverEnv } from "@/server/config/env";
import { ok } from "@/server/http/response";
import { aiStatus } from "@/server/services/translation-pipeline";

/** GET /api/health — 서버 상태, 백엔드 방식, AI 서버·로컬 모델 준비 여부 */
export async function GET() {
  return ok<HealthInfo>({
    status: "ok",
    backend: backendKind,
    version: serverEnv.appVersion,
    time: new Date().toISOString(),
    ai: await aiStatus(),
  });
}
