import { routeToBackend } from "@/server/gateway/backend-gateway";
import { guardAdmin } from "@/server/guards/admin-guard";
import { fail } from "@/server/http/response";
import { startLearning } from "@/server/services/language-learning";

/**
 * POST /api/learn  (JSON: LearnRequest) → 202 { ok, data: LearnJob }
 * 허용 목록 사이트에서 언어 표현을 배우는 작업을 만든다. 상태는 GET /api/jobs/{id} 로 조회.
 */
export async function POST(req: Request) {
  try {
    guardAdmin(req);
    return await routeToBackend(req, "/learn", () => startLearning(req));
  } catch (err) {
    return fail(err);
  }
}
