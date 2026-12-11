import { routeToBackend } from "@/server/gateway/backend-gateway";
import { guardAdmin } from "@/server/guards/admin-guard";
import { fail } from "@/server/http/response";
import { removeEntry } from "@/server/services/language-learning";

/** DELETE /api/learn/entries/{id} — 잘못 배운 표현 삭제 */
export async function DELETE(req: Request, ctx: RouteContext<"/api/learn/entries/[id]">) {
  try {
    guardAdmin(req);
    const { id } = await ctx.params;
    return await routeToBackend(req, `/learn/entries/${encodeURIComponent(id)}`, () => removeEntry(id));
  } catch (err) {
    return fail(err);
  }
}
