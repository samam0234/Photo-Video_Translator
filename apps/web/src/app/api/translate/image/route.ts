import { routeToBackend } from "@/server/gateway/backend-gateway";
import { guardMode } from "@/server/guards/mode-guard";
import { fail } from "@/server/http/response";
import { createJob } from "@/server/services/translation-pipeline";

/**
 * POST /api/translate/image  (multipart/form-data) → 202 { ok, data: Job }
 *   file: 이미지 파일, sourceLang: 원문 언어(기본 auto), targetLang: 번역 언어(기본 ko)
 * 흐름: 모드 가드 → (내부 처리 | 메인 백엔드 전달) → AI 서버에 작업 생성
 * 결과는 GET /api/jobs/{id} 로 조회, 파일은 GET /api/jobs/{id}/files/{name}
 */
export async function POST(req: Request) {
  try {
    const { mode } = await guardMode(req);
    return await routeToBackend(req, "/translate/image", () => createJob(req, "image", mode));
  } catch (err) {
    return fail(err);
  }
}
