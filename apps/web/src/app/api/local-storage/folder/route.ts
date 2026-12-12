import { routeToBackend } from "@/server/gateway/backend-gateway";
import { fail, ok } from "@/server/http/response";
import { selectFolder } from "@/server/services/local-storage";

/** POST /api/local-storage/folder — 드라이브·폴더에 쓸 수 있는지 확인하고 저장 위치로 받는다 */
export async function POST(req: Request) {
  try {
    return await routeToBackend(req, "/local-storage/folder", async () => {
      const body = (await req.json()) as { path?: string };
      return ok(await selectFolder(String(body.path ?? "")));
    });
  } catch (err) {
    return fail(err);
  }
}
