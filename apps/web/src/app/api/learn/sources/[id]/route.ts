import { routeToBackend } from "@/server/gateway/backend-gateway";
import { guardAdmin } from "@/server/guards/admin-guard";
import { fail } from "@/server/http/response";
import { removeSource } from "@/server/services/language-learning";

/** DELETE /api/learn/sources/{id} — 허용 사이트 삭제 (이미 배운 표현은 남는다) */
export async function DELETE(req: Request, ctx: RouteContext<"/api/learn/sources/[id]">) {
  try {
    guardAdmin(req);
    const { id } = await ctx.params;
    return await routeToBackend(req, `/learn/sources/${encodeURIComponent(id)}`, () => removeSource(id));
  } catch (err) {
    return fail(err);
  }
}
