import {
  MODE_HEADER,
  type ApiResponse,
  type AppMode,
  type HealthInfo,
  type Job,
  type Language,
  type MediaKind,
  type VideoTarget,
} from "@/shared/contracts";

/**
 * 프론트엔드 → 백엔드 호출은 전부 이 파일을 거친다.
 * 프론트는 항상 같은 출처의 /api/* 만 호출하므로, 백엔드를 분리해도 이 파일은 바뀌지 않는다.
 */
async function request<T>(input: string, init?: RequestInit): Promise<ApiResponse<T>> {
  try {
    const res = await fetch(input, { cache: "no-store", ...init });
    return (await res.json()) as ApiResponse<T>;
  } catch {
    return { ok: false, error: { code: "UPSTREAM_ERROR", message: "서버에 연결할 수 없습니다." } };
  }
}

export const api = {
  health: () => request<HealthInfo>("/api/health"),
  languages: () => request<Language[]>("/api/languages"),
  /** 번역 작업 생성 → 곧바로 Job(대기 상태)을 돌려받는다 */
  createJob: (
    kind: MediaKind,
    file: File,
    sourceLang: string,
    targetLang: string,
    mode: AppMode,
    targets: VideoTarget[] = [],
  ) => {
    const form = new FormData();
    form.set("file", file);
    form.set("sourceLang", sourceLang);
    form.set("targetLang", targetLang);
    if (kind === "video") form.set("targets", targets.join(","));
    return request<Job>(`/api/translate/${kind}`, {
      method: "POST",
      body: form,
      headers: { [MODE_HEADER]: mode },
    });
  },
  getJob: (id: string) => request<Job>(`/api/jobs/${encodeURIComponent(id)}`),
  fileUrl: (id: string, name: string) => `/api/jobs/${encodeURIComponent(id)}/files/${encodeURIComponent(name)}`,
};
