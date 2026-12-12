/**
 * 번역 작업 서비스 — FastAPI AI 서버에 작업을 만들고, 상태와 결과 파일을 가져온다.
 *
 * 실제 인식·번역·결과 파일 생성은 AI 서버가 한다. Next.js 는 모드 확인 후 요청을 전달만 한다.
 * 업로드 본문은 메모리에 올리지 않고 그대로 흘려보낸다(스트리밍) → 큰 영상도 처리 가능.
 * 형식·크기 검증은 AI 서버(apps/ai-server/app/main.py)에서 한다.
 */
import { MODE_HEADER, type AppMode, type MediaKind } from "@/shared/contracts";
import { serverEnv } from "@/server/config/env";
import { ApiError } from "@/server/http/response";
import { aiServerFor } from "./providers";

const AI_DOWN = new ApiError(
  503,
  "UPSTREAM_ERROR",
  "AI 서버에 연결할 수 없습니다. 루트 폴더에서 `npm run ai` 로 AI 서버를 실행하세요.",
);

export async function callAi(url: string, init?: RequestInit): Promise<Response> {
  try {
    return await fetch(url, { cache: "no-store", ...init });
  } catch {
    throw AI_DOWN;
  }
}

/** AI 서버 응답을 그대로 돌려준다 (봉투 형식이 같으므로 변환 불필요) */
export function passThrough(res: Response, extraHeaders: string[] = []): Response {
  const headers = new Headers();
  for (const name of ["content-type", "content-length", ...extraHeaders]) {
    const v = res.headers.get(name);
    if (v) headers.set(name, v);
  }
  return new Response(res.body, { status: res.status, headers });
}

export async function createJob(req: Request, kind: MediaKind, mode: AppMode): Promise<Response> {
  const base = aiServerFor(mode);
  const contentType = req.headers.get("content-type") ?? "";
  if (!contentType.startsWith("multipart/form-data")) {
    throw new ApiError(400, "BAD_REQUEST", "multipart/form-data 형식이어야 합니다.");
  }
  const res = await callAi(`${base}/jobs/${kind}`, {
    method: "POST",
    headers: { "content-type": contentType, [MODE_HEADER]: mode }, // 온라인이면 AI 서버가 API 끊김 시 로컬로 전환
    body: req.body,
    duplex: "half", // 요청 본문 스트리밍 전달 (Node fetch)
  } as RequestInit & { duplex: "half" });
  return passThrough(res);
}

export async function getJob(id: string): Promise<Response> {
  return passThrough(await callAi(`${serverEnv.aiServerUrl}/jobs/${encodeURIComponent(id)}`));
}

/** 완료된 작업의 원본 사진과 결과를 LZMA(.pvx)로 받는다. */
export async function getJobArchive(id: string): Promise<Response> {
  const res = await callAi(`${serverEnv.aiServerUrl}/jobs/${encodeURIComponent(id)}/archive`);
  return passThrough(res, ["content-disposition"]);
}

/** 결과 파일 다운로드. Range 를 전달해 영상 미리보기에서 구간 이동(탐색)이 되게 한다. */
export async function getJobFile(req: Request, id: string, name: string): Promise<Response> {
  const headers: HeadersInit = {};
  const range = req.headers.get("range");
  if (range) headers.range = range;
  const res = await callAi(
    `${serverEnv.aiServerUrl}/jobs/${encodeURIComponent(id)}/files/${encodeURIComponent(name)}`,
    { headers },
  );
  return passThrough(res, ["content-disposition", "accept-ranges", "content-range", "last-modified", "etag"]);
}

/** AI 서버 상태 (헬스 체크 전용이라 3초 제한 — 번역 작업에는 시간 제한을 두지 않는다) */
export async function aiStatus() {
  try {
    const res = await fetch(`${serverEnv.aiServerUrl}/health`, { cache: "no-store", signal: AbortSignal.timeout(3000) });
    const body = await res.json();
    const d = body?.data ?? {};
    return {
      reachable: true,
      model: d.model as string | undefined,
      ollamaReachable: Boolean(d.ollama?.reachable),
      modelAvailable: Boolean(d.ollama?.modelAvailable),
      queue: typeof d.queue === "number" ? d.queue : undefined,
    };
  } catch {
    return { reachable: false };
  }
}
