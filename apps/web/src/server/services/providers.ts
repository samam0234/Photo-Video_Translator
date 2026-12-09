/**
 * AI 공급자(Provider) 선택 — 모드에 따라 어느 AI 가 처리할지 정한다.
 *
 * - local  : FastAPI AI 서버(apps/ai-server) → Ollama gemma4:e4b (이미지·음성 인식 + 번역)
 * - online : 클라우드 API (Gemini / Whisper / DeepL 등) — 작업 보류
 *            API 가 끊기면 AI 서버가 로컬 gemma4:e4b 로 자동 전환한다 (apps/ai-server/app/engine.py).
 *            그래서 두 모드 모두 같은 AI 서버로 보낸다. 온라인 요청 허용 여부는 mode-guard 가 정한다.
 */
import type { AppMode } from "@/shared/contracts";
import { serverEnv } from "@/server/config/env";

/** 메인 백엔드 분리 시 모드별 주소가 달라질 수 있어 mode 인자를 유지한다. */
export function aiServerFor(mode: AppMode): string {
  void mode;
  return serverEnv.aiServerUrl;
}
