import { routeToBackend } from "@/server/gateway/backend-gateway";
import { fail } from "@/server/http/response";
import { getJobArchive } from "@/server/services/translation-pipeline";

/** GET /api/jobs/{id}/archive — 완료된 번역을 ZIP보다 작은 LZMA(.pvx)로 받는다 */
export async function GET(req: Request, ctx: RouteContext<"/api/jobs/[id]/archive">) {
  try {
    const { id } = await ctx.params;
    return await routeToBackend(req, `/jobs/${encodeURIComponent(id)}/archive`, () => getJobArchive(id));
  } catch (err) {
    return fail(err);
  }
}
