import { routeToBackend } from "@/server/gateway/backend-gateway";
import { fail, ok } from "@/server/http/response";
import { listDrives } from "@/server/services/local-storage";

/** GET /api/local-storage/drives — 이 컴퓨터의 드라이브 목록 */
export async function GET(req: Request) {
  try {
    return await routeToBackend(req, "/local-storage/drives", async () => ok(await listDrives()));
  } catch (err) {
    return fail(err);
  }
}
