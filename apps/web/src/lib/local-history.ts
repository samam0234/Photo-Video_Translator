import type { Job, MediaKind } from "@/shared/contracts";

/** 최근 번역 목록은 브라우저 localStorage 에만 둔다. 파일 바이트는 넣지 않는다. */
const KEY = "pvt.recent";
const MAX = 40;

export type RecentRecord = {
  id: string;
  fileName: string;
  kind: MediaKind;
  createdAt: string;
  sourceLang: string;
  targetLang: string;
  savedFile: string | null;
};

export function listRecent(): RecentRecord[] {
  try {
    const raw = localStorage.getItem(KEY);
    const parsed = raw ? (JSON.parse(raw) as RecentRecord[]) : [];
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

export function rememberJob(job: Job) {
  if (job.status !== "done") return;
  const next: RecentRecord = {
    id: job.id,
    fileName: job.fileName,
    kind: job.kind,
    createdAt: job.createdAt,
    sourceLang: job.sourceLang,
    targetLang: job.targetLang,
    savedFile: listRecent().find((item) => item.id === job.id)?.savedFile ?? null,
  };
  const items = [next, ...listRecent().filter((item) => item.id !== job.id)].slice(0, MAX);
  localStorage.setItem(KEY, JSON.stringify(items));
}

export function markSaved(id: string, savedFile: string) {
  const items = listRecent().map((item) => (item.id === id ? { ...item, savedFile } : item));
  localStorage.setItem(KEY, JSON.stringify(items));
}

export function forgetRecent(id: string) {
  const items = listRecent().filter((item) => item.id !== id);
  localStorage.setItem(KEY, JSON.stringify(items));
}
