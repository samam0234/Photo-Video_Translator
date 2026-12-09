import { routeToBackend } from "@/server/gateway/backend-gateway";
import { fail } from "@/server/http/response";
import { getJobFile } from "@/server/services/translation-pipeline";

/** GET /api/jobs/{id}/files/{name} — 번역 이미지(PNG)·번역 영상(MP4)·자막(SRT)·텍스트(TXT) 다운로드 */
export async function GET(req: Request, ctx: RouteContext<"/api/jobs/[id]/files/[name]">) {
  try {
    const { id, name } = await ctx.params;
    return await routeToBackend(
      req,
      `/jobs/${encodeURIComponent(id)}/files/${encodeURIComponent(name)}`,
      () => getJobFile(req, id, name),
    );
  } catch (err) {
    return fail(err);
  }
}
