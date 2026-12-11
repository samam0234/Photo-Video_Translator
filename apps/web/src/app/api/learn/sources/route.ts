import { routeToBackend } from "@/server/gateway/backend-gateway";
import { guardAdmin } from "@/server/guards/admin-guard";
import { fail } from "@/server/http/response";
import { addSource, listSources } from "@/server/services/language-learning";

/** GET /api/learn/sources — 학습 허용 사이트 목록 */
export async function GET(req: Request) {
  try {
    guardAdmin(req);
    return await routeToBackend(req, "/learn/sources", () => listSources());
  } catch (err) {
    return fail(err);
  }
}

/** POST /api/learn/sources  (JSON: { domain, note? }) — 허용 사이트 추가 */
export async function POST(req: Request) {
  try {
    guardAdmin(req);
    return await routeToBackend(req, "/learn/sources", () => addSource(req));
  } catch (err) {
    return fail(err);
  }
}
