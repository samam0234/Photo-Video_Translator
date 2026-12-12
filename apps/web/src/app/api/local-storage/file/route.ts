import { routeToBackend } from "@/server/gateway/backend-gateway";
import { fail, ok } from "@/server/http/response";
import { deleteRecord, openRecord, writeRecord } from "@/server/services/local-storage";

function query(req: Request) {
  const url = new URL(req.url);
  return { path: url.searchParams.get("path") ?? "", name: url.searchParams.get("name") ?? "" };
}

/** PUT /api/local-storage/file — 지정한 폴더에 .pvx 기록을 쓴다 */
export async function PUT(req: Request) {
  try {
    return await routeToBackend(req, "/local-storage/file", async () => {
      const { path, name } = query(req);
      return ok(await writeRecord(path, name, req.body));
    });
  } catch (err) {
    return fail(err);
  }
}

/** DELETE /api/local-storage/file — 지정한 폴더의 .pvx 기록을 지운다. 이미 없으면 성공으로 본다. */
export async function DELETE(req: Request) {
  try {
    return await routeToBackend(req, "/local-storage/file", async () => {
      const { path, name } = query(req);
      return ok(await deleteRecord(path, name));
    });
  } catch (err) {
    return fail(err);
  }
}

/** GET /api/local-storage/file — 지정한 폴더의 .pvx 기록을 읽는다 */
export async function GET(req: Request) {
  try {
    return await routeToBackend(req, "/local-storage/file", async () => {
      const { path, name } = query(req);
      const file = await openRecord(path, name);
      return new Response(file.stream, {
        headers: {
          "content-type": "application/octet-stream",
          "content-length": String(file.size),
        },
      });
    });
  } catch (err) {
    return fail(err);
  }
}
