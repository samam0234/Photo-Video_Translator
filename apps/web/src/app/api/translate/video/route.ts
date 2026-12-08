import { routeToBackend } from "@/server/gateway/backend-gateway";
import { guardMode } from "@/server/guards/mode-guard";
import { fail } from "@/server/http/response";
import { createJob } from "@/server/services/translation-pipeline";

/**
 * POST /api/translate/video  (multipart/form-data) → 202 { ok, data: Job }
 *   file: 영상/음성 파일, sourceLang, targetLang
 * AI 서버 처리: 음성 추출(ffmpeg) → 무음 구간 분할 → 음성 인식 → 번역 → SRT → 자막 입힌 MP4
 */
export async function POST(req: Request) {
  try {
    const { mode } = await guardMode(req);
    return await routeToBackend(req, "/translate/video", () => createJob(req, "video", mode));
  } catch (err) {
    return fail(err);
  }
}
