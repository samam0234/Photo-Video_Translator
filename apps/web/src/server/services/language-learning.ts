/**
 * 웹 언어 학습 서비스 — 허용 사이트 관리, 학습 작업 생성, 용어집 조회·삭제를 AI 서버에 전달한다.
 *
 * 실제 웹 읽기(robots.txt·허용 목록·사설 주소 차단)와 표현 추출은 AI 서버(app/crawler.py, app/learning.py)가 한다.
 * 학습 작업 상태는 번역 작업과 같은 GET /api/jobs/{id} 로 조회한다.
 */
import { serverEnv } from "@/server/config/env";
import { ApiError } from "@/server/http/response";
import { callAi, passThrough } from "./translation-pipeline";

const base = () => serverEnv.aiServerUrl;

async function jsonBody(req: Request): Promise<string> {
  try {
    return JSON.stringify(await req.json());
  } catch {
    throw new ApiError(400, "BAD_REQUEST", "JSON 본문이 필요합니다.");
  }
}

const postJson = async (path: string, req: Request) =>
  passThrough(await callAi(`${base()}${path}`, { method: "POST", headers: { "content-type": "application/json" }, body: await jsonBody(req) }));

export const listSources = async () => passThrough(await callAi(`${base()}/learn/sources`));
export const addSource = (req: Request) => postJson("/learn/sources", req);
export const removeSource = async (id: string) =>
  passThrough(await callAi(`${base()}/learn/sources/${encodeURIComponent(id)}`, { method: "DELETE" }));

export const startLearning = (req: Request) => postJson("/learn", req);

export async function listEntries(req: Request) {
  const src = new URL(req.url).searchParams;
  const qs = new URLSearchParams();
  for (const key of ["sourceLang", "targetLang", "q", "limit"]) {
    const v = src.get(key);
    if (v) qs.set(key, v);
  }
  return passThrough(await callAi(`${base()}/learn/entries?${qs}`));
}

export const removeEntry = async (id: string) =>
  passThrough(await callAi(`${base()}/learn/entries/${encodeURIComponent(id)}`, { method: "DELETE" }));
