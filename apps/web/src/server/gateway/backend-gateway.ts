import { backendKind, serverEnv } from "@/server/config/env";
import { MODE_HEADER } from "@/shared/contracts";

/**
 * 백엔드 게이트웨이 — "Next.js 내부 처리" 와 "분리된 메인 백엔드로 전달" 을 한 곳에서 결정한다.
 *
 * - 지금(기본): MAIN_BACKEND_URL 이 비어 있음 → internal() 실행 (Next.js 가 직접 처리)
 * - 백엔드 분리 후: MAIN_BACKEND_URL 설정 → 같은 경로로 메인 백엔드에 전달 (Next.js 는 얇은 BFF)
 *
 * Route Handler 는 항상 이 함수를 통해 처리하므로, 분리 시 프론트엔드 코드는 바꿀 필요가 없다.
 */
export async function routeToBackend(
  req: Request,
  backendPath: string,
  internal: () => Promise<Response>,
): Promise<Response> {
  if (backendKind === "internal") return internal();
  return forwardToMainBackend(req, backendPath);
}

const FORWARD_HEADERS = ["content-type", "authorization", "accept-language", MODE_HEADER, "x-admin-token"];

async function forwardToMainBackend(req: Request, backendPath: string): Promise<Response> {
  const target = new URL(backendPath, serverEnv.mainBackendUrl!);
  const headers = new Headers();
  for (const name of FORWARD_HEADERS) {
    const value = req.headers.get(name);
    if (value) headers.set(name, value);
  }
  try {
    const upstream = await fetch(target, {
      method: req.method,
      headers,
      body: req.method === "GET" || req.method === "HEAD" ? undefined : req.body,
      // 스트리밍 요청 본문을 그대로 넘기기 위해 필요 (Node fetch)
      duplex: "half",
    } as RequestInit & { duplex: "half" });
    return new Response(upstream.body, { status: upstream.status, headers: upstream.headers });
  } catch (err) {
    console.error("[gateway] main backend unreachable", err);
    return Response.json(
      { ok: false, error: { code: "UPSTREAM_ERROR", message: "메인 백엔드에 연결할 수 없습니다." } },
      { status: 502 },
    );
  }
}
