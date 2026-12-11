"use client";

import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api-client";
import { useModeStore } from "@/store/mode-store";
import type { Job, JobFile, Language, MediaKind, Segment, VideoTarget } from "@/shared/contracts";

const POLL_MS = 1500;
const JOB_KEY = "pvt.jobId";

const kindOf = (file: File): MediaKind | null =>
  file.type.startsWith("image/") ? "image" : file.type.startsWith("video/") || file.type.startsWith("audio/") ? "video" : null;

const fmtSize = (n: number) => (n > 1024 * 1024 ? `${(n / 1024 / 1024).toFixed(1)}MB` : `${Math.max(1, Math.round(n / 1024))}KB`);
const fmtTime = (s: number) => (s >= 60 ? `${Math.floor(s / 60)}분 ${Math.round(s % 60)}초` : `${s.toFixed(0)}초`);
const MAX_UPLOAD_BYTES = 2 * 1024 * 1024 * 1024;

/** 영상 시작(0초)부터의 시각. 15분 이상도 분·초로 읽히게 한다. */
const fmtCue = (sec: number) => {
  const total = Math.max(0, Math.floor(sec));
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  const body = `${m}분 ${String(s).padStart(2, "0")}초`;
  return h > 0 ? `${h}시간 ${body}` : body;
};

/** 업로드 → 언어 선택 → 작업 생성 → (완료될 때까지 무제한 조회) → 결과 표시·파일 다운로드 */
export function Translator() {
  const mode = useModeStore((s) => s.mode);
  const [languages, setLanguages] = useState<Language[]>([]);
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [mediaMode, setMediaMode] = useState<MediaKind>("image");
  const [wantAudio, setWantAudio] = useState(true);
  const [wantOnscreen, setWantOnscreen] = useState(false);
  const [sourceLang, setSourceLang] = useState("auto");
  const [targetLang, setTargetLang] = useState("ko");
  const [submitting, setSubmitting] = useState(false);
  const [job, setJob] = useState<Job | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reconnecting, setReconnecting] = useState(false);
  const [dragging, setDragging] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const pollRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    api.languages().then((r) => r.ok && setLanguages(r.data));
    const saved = localStorage.getItem(JOB_KEY);
    if (saved) void restore(saved);
    return () => {
      if (pollRef.current) clearTimeout(pollRef.current);
    };
    // 마운트 때 한 번만 이전 작업을 이어 본다.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => () => void (preview && URL.revokeObjectURL(preview)), [preview]);

  const running = submitting || job?.status === "queued" || job?.status === "running";

  const clearFile = () => {
    setFile(null);
    setPreview(null);
    if (inputRef.current) inputRef.current.value = "";
  };

  const chooseMode = (next: MediaKind) => {
    if (running || next === mediaMode) return;
    setMediaMode(next);
    setError(null);
    if (file && kindOf(file) !== next) clearFile();
  };

  const pick = (f: File | undefined) => {
    if (!f || running) return;
    const kind = kindOf(f);
    if (!kind) {
      setError("이미지 또는 영상/음성 파일만 올릴 수 있습니다.");
      return;
    }
    if (f.size > MAX_UPLOAD_BYTES) {
      setError("파일은 2GB 이하여야 합니다. 15분 안팎 영상은 이 한도 안에서 올릴 수 있습니다.");
      return;
    }
    if (kind !== mediaMode) {
      setError(
        mediaMode === "image"
          ? "사진 모드에서는 이미지만 올릴 수 있습니다."
          : "영상 모드에서는 영상 또는 음성 파일만 올릴 수 있습니다.",
      );
      return;
    }
    setFile(f);
    setPreview(URL.createObjectURL(f));
    setJob(null);
    setError(null);
    localStorage.removeItem(JOB_KEY);
  };

  const restore = async (id: string) => {
    const r = await api.getJob(id);
    if (!r.ok) {
      if (r.error.code === "BAD_REQUEST") localStorage.removeItem(JOB_KEY);
      return;
    }
    setJob(r.data);
    if (r.data.status === "queued" || r.data.status === "running") poll(r.data.id);
  };

  /**
   * 작업이 완료/실패할 때까지 계속 조회한다 (시간 제한 없음 — 필수 규칙).
   * 서버 연결이 잠시 끊겨도 포기하지 않고 다시 시도한다.
   */
  const poll = (id: string) => {
    pollRef.current = setTimeout(async () => {
      const r = await api.getJob(id);
      if (r.ok) {
        setReconnecting(false);
        setJob(r.data);
        if (r.data.status === "done" || r.data.status === "failed") return;
      } else if (r.error.code === "BAD_REQUEST") {
        localStorage.removeItem(JOB_KEY);
        setError(`[${r.error.code}] ${r.error.message}`);
        return;
      } else {
        setReconnecting(true);
      }
      poll(id);
    }, POLL_MS);
  };

  const start = async () => {
    if (!file || running) return;
    if (mediaMode === "video" && !wantAudio && !wantOnscreen) {
      setError("음성 또는 내부 텍스트 중 하나 이상을 선택하세요.");
      return;
    }
    setSubmitting(true);
    setError(null);
    setJob(null);
    const targets: VideoTarget[] = mediaMode === "video" ? [...(wantAudio ? ["audio" as const] : []), ...(wantOnscreen ? ["onscreen" as const] : [])] : [];
    const r = await api.createJob(mediaMode, file, sourceLang, targetLang, mode, targets);
    setSubmitting(false);
    if (!r.ok) {
      setError(`[${r.error.code}] ${r.error.message}`);
      return;
    }
    setJob(r.data);
    localStorage.setItem(JOB_KEY, r.data.id);
    poll(r.data.id);
  };

  const kind = file ? kindOf(file) : null;
  const result = job?.result ?? null;
  const videoReady = wantAudio || wantOnscreen;

  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)]">
      {/* 입력 영역 */}
      <section className="space-y-4">
        <div className="flex rounded-lg border border-line p-0.5" role="radiogroup" aria-label="번역 종류">
          {(
            [
              ["image", "사진"],
              ["video", "영상"],
            ] as const
          ).map(([value, label]) => (
            <button
              key={value}
              type="button"
              role="radio"
              aria-checked={mediaMode === value}
              disabled={running}
              onClick={() => chooseMode(value)}
              className={`flex-1 rounded-md px-3 py-1.5 text-sm font-medium transition disabled:cursor-not-allowed disabled:opacity-40 ${
                mediaMode === value ? "bg-accent text-white" : "text-muted hover:text-fg"
              }`}
            >
              {label}
            </button>
          ))}
        </div>
        {mediaMode === "video" && (
          <fieldset className="space-y-2 rounded-xl border border-line p-3" disabled={running}>
            <legend className="px-1 text-xs font-medium text-muted">영상에서 번역할 것</legend>
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={wantAudio} onChange={(e) => setWantAudio(e.target.checked)} />
              음성
            </label>
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={wantOnscreen} onChange={(e) => setWantOnscreen(e.target.checked)} />
              내부 텍스트 (화면 속 글자)
            </label>
            <p className="text-xs text-muted">
              선택한 항목만 번역합니다. 내부 텍스트는 일정 간격으로 화면을 읽어 위쪽 자막으로 넣습니다.
            </p>
          </fieldset>
        )}
        <div
          onClick={() => !running && inputRef.current?.click()}
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragging(false);
            pick(e.dataTransfer.files[0]);
          }}
          className={`flex min-h-56 flex-col items-center justify-center gap-2 rounded-xl border-2 border-dashed p-4 text-center transition ${
            running ? "cursor-not-allowed opacity-70" : "cursor-pointer"
          } ${dragging ? "border-accent bg-accent/5" : "border-line hover:border-accent/60"}`}
        >
          <input
            ref={inputRef}
            type="file"
            accept={mediaMode === "image" ? "image/*" : "video/*,audio/*"}
            className="hidden"
            onChange={(e) => pick(e.target.files?.[0])}
          />
          {preview && kind === "image" && (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={preview} alt="업로드한 이미지 미리보기" className="max-h-64 rounded-lg object-contain" />
          )}
          {preview && kind === "video" && (
            <video src={preview} controls className="max-h-64 rounded-lg" onClick={(e) => e.stopPropagation()} />
          )}
          {!preview && (
            <>
              <p className="font-medium">파일을 끌어다 놓거나 클릭해서 선택</p>
              <p className="text-xs text-muted">
                {mediaMode === "image" ? "이미지(JPG, PNG…)" : "영상(MP4, 2GB까지) · 음성(MP3, WAV…)"}
              </p>
            </>
          )}
          {file && <p className="text-xs break-all text-muted">{file.name}</p>}
          {!file && job && <p className="text-xs break-all text-muted">이어서 보는 작업: {job.fileName}</p>}
        </div>

        <div className="grid grid-cols-[1fr_auto_1fr] items-end gap-2">
          <LangSelect label="원문 언어" value={sourceLang} onChange={setSourceLang} languages={languages} />
          <span className="pb-2 text-muted">→</span>
          <LangSelect
            label="번역 언어"
            value={targetLang}
            onChange={setTargetLang}
            languages={languages.filter((l) => l.code !== "auto")}
          />
        </div>

        <button
          onClick={start}
          disabled={!file || running || (mediaMode === "video" && !videoReady)}
          className="w-full rounded-lg bg-accent py-2.5 font-semibold text-white transition hover:opacity-90 disabled:opacity-40"
        >
          {submitting ? "업로드 중…" : running ? "처리 중…" : "번역 시작"}
        </button>

        <p className="text-xs text-muted">
          현재 모드: <b className="text-fg">{mode === "local" ? "로컬 (gemma4:e4b)" : "온라인"}</b>
          {mode === "online" && " — 온라인 모드(클라우드 API)는 작업 보류 중입니다."}
        </p>
        {error && <p className="rounded-lg bg-bad/10 px-3 py-2 text-sm text-bad">{error}</p>}
        {job && <JobProgress job={job} reconnecting={reconnecting} />}
      </section>

      {/* 결과 영역 */}
      <section className="space-y-3">
        {result?.mock && (
          <p className="rounded-lg bg-warn/15 px-3 py-2 text-xs text-fg">
            ⚠ 지금 결과는 실제 AI 가 아닌 <b>Mock(가짜) 데이터</b>입니다.
          </p>
        )}
        {job && job.files.length > 0 && <ResultFiles job={job} />}
        <div className="grid gap-3 sm:grid-cols-2">
          <TextPanel title={`원문${result ? ` (${result.sourceLang})` : ""}`} text={result?.originalText} />
          <TextPanel title={`번역${result ? ` (${result.targetLang})` : ""}`} text={result?.translatedText} />
        </div>
        {result?.segments && result.segments.length > 0 && <CueTimeline segments={result.segments} />}
        {result && (
          <p className="text-xs text-muted">
            인식: {result.provider.recognizer} · 번역: {result.provider.translator}
            {job?.lexiconUsed ? ` · 웹 학습 용어 ${job.lexiconUsed}개 참고` : ""} · 작업 {result.id.slice(0, 8)}
          </p>
        )}
      </section>
    </div>
  );
}

function JobProgress({ job, reconnecting }: { job: Job; reconnecting: boolean }) {
  const pct = job.progress ? Math.round((job.progress.current / job.progress.total) * 100) : null;
  const active = job.status === "queued" || job.status === "running";
  return (
    <div className="space-y-2 rounded-xl border border-line bg-surface p-3 text-sm" aria-live="polite">
      <div className="flex items-center justify-between gap-2">
        <span className="flex items-center gap-2 font-medium">
          {active && <span className="h-2 w-2 animate-pulse rounded-full bg-accent" />}
          {job.status === "done" && <span className="h-2 w-2 rounded-full bg-ok" />}
          {job.status === "failed" && <span className="h-2 w-2 rounded-full bg-bad" />}
          {job.stageLabel}
          {job.progress && ` (${job.progress.current}/${job.progress.total})`}
        </span>
        <span className="font-mono text-xs text-muted">{fmtTime(job.elapsedSec)}</span>
      </div>
      <div className="h-1.5 overflow-hidden rounded-full bg-line">
        <div
          className={`h-full rounded-full transition-all ${job.status === "failed" ? "bg-bad" : "bg-accent"} ${
            active && pct === null ? "w-1/3 animate-pulse" : ""
          }`}
          style={pct !== null || !active ? { width: `${job.status === "done" ? 100 : (pct ?? 100)}%` } : undefined}
        />
      </div>
      <p className="text-xs text-muted">
        {job.status === "queued" && job.queuePosition ? `대기 순번 ${job.queuePosition} · ` : ""}
        생성 토큰 {job.tokens.toLocaleString()}
        {active && " · 로컬 모델은 작업이 끝날 때까지 시간 제한 없이 실행됩니다"}
      </p>
      {reconnecting && <p className="text-xs text-warn">AI 서버 응답이 없어 다시 연결하는 중… (작업은 계속 진행됩니다)</p>}
      {job.notice && active && <p className="text-xs text-warn">{job.notice}</p>}
      {job.fallback && (
        <p className="rounded-md bg-warn/15 px-2 py-1.5 text-xs text-fg">
          온라인 API 연결이 끊겨 <b>로컬 모델(gemma4:e4b)로 자동 전환</b>했습니다. 이 작업은 끝까지 로컬로 처리됩니다.
          <span className="block text-muted">이유: {job.fallback.reason}</span>
        </p>
      )}
      {job.error && <p className="text-xs text-bad">실패: {job.error}</p>}
    </div>
  );
}

function ResultFiles({ job }: { job: Job }) {
  const media = job.files.find((f) => f.mime.startsWith("image/") || f.mime.startsWith("video/"));
  return (
    <div className="space-y-3 rounded-xl border border-line bg-surface p-3">
      <h2 className="text-sm font-semibold">번역 결과 파일</h2>
      {media?.mime.startsWith("image/") && (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={api.fileUrl(job.id, media.name)} alt="번역된 이미지" className="max-h-80 w-full rounded-lg object-contain" />
      )}
      {media?.mime.startsWith("video/") && (
        <video src={api.fileUrl(job.id, media.name)} controls className="max-h-80 w-full rounded-lg bg-black" />
      )}
      <ul className="flex flex-wrap gap-2">
        {job.files.map((f: JobFile) => (
          <li key={f.name}>
            <a
              href={api.fileUrl(job.id, f.name)}
              download={f.name}
              className="inline-flex items-center gap-1.5 rounded-lg border border-line px-3 py-1.5 text-xs font-medium hover:border-accent hover:text-accent"
            >
              ⬇ {f.label} <span className="text-muted">{fmtSize(f.size)}</span>
            </a>
          </li>
        ))}
      </ul>
    </div>
  );
}

function CueTimeline({ segments }: { segments: Segment[] }) {
  const cues = [...segments].sort((a, b) => a.start - b.start || (a.track === "onscreen" ? 1 : 0) - (b.track === "onscreen" ? 1 : 0));
  return (
    <div className="rounded-xl border border-line bg-surface p-3">
      <h2 className="text-sm font-semibold">영상 시간순</h2>
      <p className="mt-1 text-xs text-muted">영상 시작부터 아래로, 그 시각에 나온 음성과 문자입니다.</p>
      <ol className="mt-3 space-y-3">
        {cues.map((s) => (
          <li key={`${s.track ?? "seg"}-${s.start}-${s.original}`} className="border-l-2 border-accent/50 pl-3">
            <p className="font-mono text-xs text-muted">
              <span className="font-semibold text-fg">{fmtCue(s.start)}</span>
              {` – ${fmtCue(s.end)}`}
              <span className="ml-2 rounded bg-line px-1.5 py-0.5 text-fg">{s.track === "onscreen" ? "문자" : "음성"}</span>
            </p>
            <p className="mt-1 text-sm whitespace-pre-wrap">{s.original}</p>
            <p className="text-sm whitespace-pre-wrap text-muted">{s.translated}</p>
          </li>
        ))}
      </ol>
    </div>
  );
}

function LangSelect(props: { label: string; value: string; onChange: (v: string) => void; languages: Language[] }) {
  return (
    <label className="text-xs text-muted">
      {props.label}
      <select
        value={props.value}
        onChange={(e) => props.onChange(e.target.value)}
        className="mt-1 w-full rounded-lg border border-line bg-surface px-2 py-2 text-sm text-fg"
      >
        {props.languages.map((l) => (
          <option key={l.code} value={l.code}>
            {l.name}
          </option>
        ))}
      </select>
    </label>
  );
}

function TextPanel({ title, text }: { title: string; text?: string }) {
  return (
    <div className="flex min-h-40 flex-col rounded-xl border border-line bg-surface">
      <div className="flex items-center justify-between border-b border-line px-3 py-2 text-xs font-medium text-muted">
        {title}
        {text && (
          <button className="hover:text-fg" onClick={() => navigator.clipboard.writeText(text)}>
            복사
          </button>
        )}
      </div>
      <p className="flex-1 px-3 py-2 text-sm whitespace-pre-wrap">
        {text || <span className="text-muted">결과가 여기에 표시됩니다.</span>}
      </p>
    </div>
  );
}
