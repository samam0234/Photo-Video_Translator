import { routeToBackend } from "@/server/gateway/backend-gateway";
import { fail, ok } from "@/server/http/response";
import { findMarkedDrive } from "@/server/services/local-storage";

/** POST /api/local-storage/mark — 폴더 창이 이름을 비운 드라이브 최상위를 표식 파일로 찾는다 */
export async function POST(req: Request) {
  try {
    return await routeToBackend(req, "/local-storage/mark", async () => {
      const body = (await req.json()) as { name?: string };
      return ok(await findMarkedDrive(String(body.name ?? "")));
    });
  } catch (err) {
    return fail(err);
  }
}
