/**
 * AI 공급자(Provider) 선택 — 모드에 따라 어느 AI 가 처리할지 정한다.
 *
 * - local  : FastAPI AI 서버(apps/ai-server) → Ollama gemma4:e4b (이미지·음성 인식 + 번역)
 * - online : 클라우드 API (Gemini / Whisper / DeepL 등) — 작업 보류
 */
import type { AppMode } from "@/shared/contracts";
import { serverEnv } from "@/server/config/env";
import { ApiError } from "@/server/http/response";

export function aiServerFor(mode: AppMode): string {
  if (mode === "online") {
    throw new ApiError(501, "NOT_IMPLEMENTED", "온라인 모드(클라우드 API)는 작업 보류 중입니다.");
  }
  return serverEnv.aiServerUrl;
}
