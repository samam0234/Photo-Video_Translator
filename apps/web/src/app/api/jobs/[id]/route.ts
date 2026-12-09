import { routeToBackend } from "@/server/gateway/backend-gateway";
import { fail } from "@/server/http/response";
import { getJob } from "@/server/services/translation-pipeline";

/** GET /api/jobs/{id} — 작업 상태·진행률·결과 조회 (화면이 완료될 때까지 반복 호출) */
export async function GET(req: Request, ctx: RouteContext<"/api/jobs/[id]">) {
  try {
    const { id } = await ctx.params;
    return await routeToBackend(req, `/jobs/${encodeURIComponent(id)}`, () => getJob(id));
  } catch (err) {
    return fail(err);
  }
}
