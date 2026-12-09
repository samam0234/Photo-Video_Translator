import { ok } from "@/server/http/response";
import { LANGUAGES } from "@/server/services/languages";

/** GET /api/languages — 선택 가능한 언어 목록 */
export async function GET() {
  return ok(LANGUAGES);
}
