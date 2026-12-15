import {
  MODE_HEADER,
  type ApiResponse,
  type AppMode,
  type HealthInfo,
  type Job,
  type Language,
  type LearnJob,
  type LearnRequest,
  type LearnSource,
  type LexiconList,
  type LocalDrive,
  type LocalFolder,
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

const adminHeaders = (token: string): Record<string, string> => (token ? { "x-admin-token": token } : {});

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
    inferSpeed: 1 | 1.5 = 1,
  ) => {
    const form = new FormData();
    form.set("file", file);
    form.set("sourceLang", sourceLang);
    form.set("targetLang", targetLang);
    form.set("inferSpeed", String(inferSpeed));
    if (kind === "video") form.set("targets", targets.join(","));
    return request<Job>(`/api/translate/${kind}`, {
      method: "POST",
      body: form,
      headers: { [MODE_HEADER]: mode },
    });
  },
  getJob: (id: string) => request<Job>(`/api/jobs/${encodeURIComponent(id)}`),
  archiveUrl: (id: string) => `/api/jobs/${encodeURIComponent(id)}/archive`,
  localDrives: () => request<LocalDrive[]>("/api/local-storage/drives"),
  selectLocalFolder: (folderPath: string) =>
    request<LocalFolder>("/api/local-storage/folder", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ path: folderPath }),
    }),
  findLocalMark: (name: string) =>
    request<LocalFolder>("/api/local-storage/mark", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ name }),
    }),
  localFileUrl: (folderPath: string, name: string) =>
    `/api/local-storage/file?path=${encodeURIComponent(folderPath)}&name=${encodeURIComponent(name)}`,
  /* 웹 언어 학습 (운영자 화면). token = LEARN_ADMIN_TOKEN (개발 서버에서는 비워도 됨) */
  learn: {
    sources: (token: string) => request<LearnSource[]>("/api/learn/sources", { headers: adminHeaders(token) }),
    addSource: (token: string, domain: string, note = "") =>
      request<LearnSource>("/api/learn/sources", {
        method: "POST",
        headers: { ...adminHeaders(token), "content-type": "application/json" },
        body: JSON.stringify({ domain, note }),
      }),
    removeSource: (token: string, id: number) =>
      request<{ removed: number }>(`/api/learn/sources/${id}`, { method: "DELETE", headers: adminHeaders(token) }),
    start: (token: string, body: LearnRequest) =>
      request<LearnJob>("/api/learn", {
        method: "POST",
        headers: { ...adminHeaders(token), "content-type": "application/json" },
        body: JSON.stringify(body),
      }),
    job: (id: string) => request<LearnJob>(`/api/jobs/${encodeURIComponent(id)}`),
    entries: (token: string, params: { sourceLang?: string; targetLang?: string; q?: string; limit?: number } = {}) => {
      const qs = new URLSearchParams();
      for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== "") qs.set(k, String(v));
      return request<LexiconList>(`/api/learn/entries?${qs}`, { headers: adminHeaders(token) });
    },
    removeEntry: (token: string, id: number) =>
      request<{ removed: number }>(`/api/learn/entries/${id}`, { method: "DELETE", headers: adminHeaders(token) }),
  },
  fileUrl: (id: string, name: string) => `/api/jobs/${encodeURIComponent(id)}/files/${encodeURIComponent(name)}`,
};
