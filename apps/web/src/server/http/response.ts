import type { ApiFailure, ApiSuccess, ErrorCode } from "@/shared/contracts";

/** 의도된 오류. Route Handler 에서 throw 하면 fail() 이 알맞은 HTTP 상태로 변환한다. */
export class ApiError extends Error {
  constructor(
    public readonly status: number,
    public readonly code: ErrorCode,
    message: string,
  ) {
    super(message);
  }
}

export function ok<T>(data: T, init?: ResponseInit): Response {
  return Response.json({ ok: true, data } satisfies ApiSuccess<T>, init);
}

export function fail(err: unknown): Response {
  if (err instanceof ApiError) {
    return Response.json(
      { ok: false, error: { code: err.code, message: err.message } } satisfies ApiFailure,
      { status: err.status },
    );
  }
  console.error("[api] unexpected error", err);
  return Response.json(
    { ok: false, error: { code: "INTERNAL", message: "서버 내부 오류가 발생했습니다." } } satisfies ApiFailure,
    { status: 500 },
  );
}
