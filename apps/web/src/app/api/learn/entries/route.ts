import { routeToBackend } from "@/server/gateway/backend-gateway";
import { guardAdmin } from "@/server/guards/admin-guard";
import { fail } from "@/server/http/response";
import { listEntries } from "@/server/services/language-learning";

/** GET /api/learn/entries?sourceLang=&targetLang=&q=&limit= — 배운 표현 목록 + 통계 */
export async function GET(req: Request) {
  try {
    guardAdmin(req);
    return await routeToBackend(req, `/learn/entries${new URL(req.url).search}`, () => listEntries(req));
  } catch (err) {
    return fail(err);
  }
}
