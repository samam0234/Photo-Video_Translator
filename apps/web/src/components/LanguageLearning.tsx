"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api-client";
import type { Language, LearnJob, LearnSource, LexiconList } from "@/shared/contracts";

const POLL_MS = 1500;
const TOKEN_KEY = "pvt.adminToken";
const JOB_KEY = "pvt.learnJobId";

const KIND_LABEL: Record<string, string> = { idiom: "관용구", slang: "속어", phrase: "표현", term: "용어", name: "고유명사" };

/**
 * 운영자 화면 — 허용 사이트 관리 → 학습 실행(완료까지 무제한 조회) → 배운 표현(용어집) 확인·삭제.
 * 사용자 번역 데이터는 여기 쌓이지 않는다. 웹에서 배운 표현만 번역할 때 참고로 쓰인다.
 */
export function LanguageLearning() {
  const [token, setToken] = useState("");
  const [languages, setLanguages] = useState<Language[]>([]);
  const [sources, setSources] = useState<LearnSource[]>([]);
  const [newDomain, setNewDomain] = useState("");
  const [newNote, setNewNote] = useState("");
  const [domain, setDomain] = useState("");
  const [seeds, setSeeds] = useState("");
  const [sourceLang, setSourceLang] = useState("ja");
  const [targetLang, setTargetLang] = useState("ko");
  const [maxPages, setMaxPages] = useState(5);
  const [job, setJob] = useState<LearnJob | null>(null);
  const [lexicon, setLexicon] = useState<LexiconList | null>(null);
  const [query, setQuery] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [retry, setRetry] = useState(0);

  const running = job?.status === "queued" || job?.status === "running";

  const loadSources = useCallback(async (t: string) => {
    const r = await api.learn.sources(t);
    if (!r.ok) return setError(`[${r.error.code}] ${r.error.message}`);
    setError(null);
    setSources(r.data);
    setDomain((d) => d || r.data[0]?.domain || "");
  }, []);

  const loadLexicon = useCallback(
    async (t: string, q = "") => {
      const r = await api.learn.entries(t, { sourceLang, targetLang, q, limit: 300 });
      if (r.ok) setLexicon(r.data);
    },
    [sourceLang, targetLang],
  );

  // 진행 중인 학습 작업은 완료·실패까지 계속 조회한다 (시간 제한 없음, 연결이 끊겨도 다시 시도)
  useEffect(() => {
    if (!job || (job.status !== "queued" && job.status !== "running")) return;
    const timer = setTimeout(async () => {
      const r = await api.learn.job(job.id);
      if (!r.ok) return setRetry((n) => n + 1);
      setJob(r.data);
      if (r.data.status === "done" || r.data.status === "failed") void loadLexicon(token, query);
    }, POLL_MS);
    return () => clearTimeout(timer);
    // job 이 바뀔 때마다 다음 조회를 예약한다
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [job, retry]);

  useEffect(() => {
    const init = async () => {
      const saved = localStorage.getItem(TOKEN_KEY) ?? "";
      const langs = await api.languages();
      setToken(saved);
      if (langs.ok) setLanguages(langs.data.filter((l) => l.code !== "auto"));
      await loadSources(saved);
      const jobId = localStorage.getItem(JOB_KEY);
      if (!jobId) return;
      const r = await api.learn.job(jobId);
      if (!r.ok || r.data.kind !== "learn") return localStorage.removeItem(JOB_KEY);
      setJob(r.data);
    };
    void init();
    // 마운트 때 한 번만
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    // 언어 쌍이 바뀌면 다시 불러온다
    api.learn.entries(token, { sourceLang, targetLang, q: query, limit: 300 }).then((r) => r.ok && setLexicon(r.data));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sourceLang, targetLang]);

  const saveToken = (t: string) => {
    setToken(t);
    localStorage.setItem(TOKEN_KEY, t);
  };

  const addSource = async () => {
    if (!newDomain.trim()) return;
    const r = await api.learn.addSource(token, newDomain.trim(), newNote.trim());
    if (!r.ok) return setError(`[${r.error.code}] ${r.error.message}`);
    setNewDomain("");
    setNewNote("");
    setDomain(r.data.domain);
    void loadSources(token);
  };

  const removeSource = async (s: LearnSource) => {
    if (!confirm(`${s.domain} 을 허용 목록에서 뺄까요? (이미 배운 표현은 남습니다)`)) return;
    const r = await api.learn.removeSource(token, s.id);
    if (!r.ok) return setError(`[${r.error.code}] ${r.error.message}`);
    if (domain === s.domain) setDomain("");
    void loadSources(token);
  };

  const start = async () => {
    if (!domain || running) return;
    setError(null);
    const r = await api.learn.start(token, {
      domain,
      seeds: seeds.split(/\s+/).map((s) => s.trim()).filter(Boolean),
      sourceLang,
      targetLang,
      maxPages,
    });
    if (!r.ok) return setError(`[${r.error.code}] ${r.error.message}`);
    setJob(r.data);
    localStorage.setItem(JOB_KEY, r.data.id);
  };

  const removeEntry = async (id: number) => {
    const r = await api.learn.removeEntry(token, id);
    if (!r.ok) return setError(`[${r.error.code}] ${r.error.message}`);
    void loadLexicon(token, query);
  };

  const langName = (code: string) => languages.find((l) => l.code === code)?.name ?? code;
  const input = "rounded-lg border border-line bg-surface px-3 py-2 text-sm outline-none focus:border-accent";
  const btn = "rounded-lg bg-accent px-4 py-2 text-sm font-medium text-white disabled:opacity-40";

  return (
    <div className="flex flex-col gap-6">
      <section className="rounded-xl border border-line bg-surface p-4 text-sm text-muted">
        AI 가 <b className="text-fg">허용한 사이트에서만</b> 실제로 쓰이는 표현(관용구·구어·용어)을 배워 용어집에 쌓고,
        번역할 때 문장에 나오는 표현만 참고합니다. robots.txt 를 지키고 페이지 원문은 저장하지 않습니다.
        사용자가 올린 사진·영상·번역 기록은 학습에 쓰지 않습니다.
        <div className="mt-3 flex items-center gap-2">
          <label htmlFor="admin-token" className="text-xs">운영자 토큰</label>
          <input
            id="admin-token"
            type="password"
            value={token}
            onChange={(e) => saveToken(e.target.value)}
            onBlur={() => void loadSources(token)}
            placeholder="LEARN_ADMIN_TOKEN (개발 서버에서는 비워도 됨)"
            className={`${input} w-80`}
          />
        </div>
      </section>

      {error && <p className="rounded-lg border border-bad/40 bg-bad/10 px-3 py-2 text-sm text-bad">{error}</p>}

      <div className="grid gap-6 lg:grid-cols-2">
        <section className="rounded-xl border border-line bg-surface p-4">
          <h2 className="mb-3 font-semibold">1. 허용 사이트</h2>
          <ul className="mb-3 flex flex-col gap-1 text-sm">
            {sources.length === 0 && <li className="text-muted">등록된 사이트가 없습니다.</li>}
            {sources.map((s) => (
              <li key={s.id} className="flex items-center justify-between gap-2 rounded-md px-2 py-1 hover:bg-background">
                <span>
                  {s.domain} {s.note && <span className="text-muted">· {s.note}</span>}
                </span>
                <button onClick={() => void removeSource(s)} className="text-xs text-bad">빼기</button>
              </li>
            ))}
          </ul>
          <div className="flex flex-wrap gap-2">
            <input value={newDomain} onChange={(e) => setNewDomain(e.target.value)} placeholder="예: www3.nhk.or.jp" className={`${input} flex-1`} />
            <input value={newNote} onChange={(e) => setNewNote(e.target.value)} placeholder="메모 (선택)" className={`${input} w-32`} />
            <button onClick={() => void addSource()} className={btn} disabled={!newDomain.trim()}>추가</button>
          </div>
          <p className="mt-2 text-xs text-muted">하위 도메인도 함께 허용됩니다. IP 주소·사설 주소는 등록·방문할 수 없습니다.</p>
        </section>

        <section className="rounded-xl border border-line bg-surface p-4">
          <h2 className="mb-3 font-semibold">2. 학습 실행</h2>
          <div className="grid grid-cols-2 gap-2 text-sm">
            <label className="col-span-2 flex flex-col gap-1">
              사이트
              <select value={domain} onChange={(e) => setDomain(e.target.value)} className={input}>
                <option value="">선택</option>
                {sources.map((s) => (
                  <option key={s.id} value={s.domain}>{s.domain}</option>
                ))}
              </select>
            </label>
            <label className="col-span-2 flex flex-col gap-1">
              시작 주소 (선택, 줄바꿈으로 여러 개)
              <textarea value={seeds} onChange={(e) => setSeeds(e.target.value)} rows={2} placeholder={domain ? `https://${domain}/...` : ""} className={input} />
            </label>
            <label className="flex flex-col gap-1">
              배울 언어
              <select value={sourceLang} onChange={(e) => setSourceLang(e.target.value)} className={input}>
                {languages.map((l) => <option key={l.code} value={l.code}>{l.name}</option>)}
              </select>
            </label>
            <label className="flex flex-col gap-1">
              번역 언어
              <select value={targetLang} onChange={(e) => setTargetLang(e.target.value)} className={input}>
                {languages.map((l) => <option key={l.code} value={l.code}>{l.name}</option>)}
              </select>
            </label>
            <label className="flex flex-col gap-1">
              최대 페이지 (1~30)
              <input type="number" min={1} max={30} value={maxPages} onChange={(e) => setMaxPages(Math.max(1, Math.min(30, Number(e.target.value) || 1)))} className={input} />
            </label>
            <div className="flex items-end">
              <button onClick={() => void start()} className={`${btn} w-full`} disabled={!domain || running || sourceLang === targetLang}>
                {running ? "학습 중…" : "학습 시작"}
              </button>
            </div>
          </div>

          {job && (
            <div className="mt-4 rounded-lg border border-line p-3 text-sm">
              <div className="flex justify-between">
                <span className="font-medium">{job.stageLabel}</span>
                <span className="text-muted">
                  {job.progress ? `${job.progress.current}/${job.progress.total} 페이지 · ` : ""}
                  {job.elapsedSec.toFixed(0)}초
                </span>
              </div>
              {job.queuePosition && <p className="text-muted">대기 순번 {job.queuePosition}</p>}
              {job.notice && <p className="text-warn">{job.notice}</p>}
              {job.error && <p className="text-bad">{job.error}</p>}
              {job.result && (
                <>
                  <p className="mt-1">
                    {job.result.pagesVisited} 페이지 방문 · 새 표현 <b>{job.result.learned}</b>개
                  </p>
                  <ul className="mt-2 max-h-40 overflow-auto text-xs text-muted">
                    {job.result.pages.map((p) => (
                      <li key={p.url} className="truncate">
                        {p.status === "learned" ? `✓ +${p.learned}` : "–"} {p.title || p.url}
                        {p.reason && ` (${p.reason})`}
                      </li>
                    ))}
                  </ul>
                </>
              )}
            </div>
          )}
        </section>
      </div>

      <section className="rounded-xl border border-line bg-surface p-4">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-semibold">
            3. 배운 표현 — {langName(sourceLang)} → {langName(targetLang)}
            {lexicon && <span className="ml-2 text-sm font-normal text-muted">{lexicon.total}개 (전체 {lexicon.stats.entries}개)</span>}
          </h2>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              void loadLexicon(token, query);
            }}
            className="flex gap-2"
          >
            <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="검색" className={input} />
            <button className={btn}>검색</button>
          </form>
        </div>
        <div className="overflow-auto">
          <table className="w-full text-left text-sm">
            <thead className="text-xs text-muted">
              <tr>
                <th className="py-1 pr-3">표현</th>
                <th className="py-1 pr-3">번역</th>
                <th className="py-1 pr-3">종류</th>
                <th className="py-1 pr-3">설명·예문</th>
                <th className="py-1 pr-3">출처</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {lexicon?.items.length === 0 && (
                <tr>
                  <td colSpan={6} className="py-4 text-center text-muted">아직 배운 표현이 없습니다.</td>
                </tr>
              )}
              {lexicon?.items.map((e) => (
                <tr key={e.id} className="border-t border-line align-top">
                  <td className="py-2 pr-3 font-medium">{e.term}</td>
                  <td className="py-2 pr-3">{e.translation}</td>
                  <td className="py-2 pr-3 text-xs text-muted">{KIND_LABEL[e.kind] ?? e.kind}{e.seen > 1 && ` ×${e.seen}`}</td>
                  <td className="py-2 pr-3 text-xs">
                    {e.note}
                    {e.example && <div className="mt-1 text-muted">“{e.example}”</div>}
                  </td>
                  <td className="py-2 pr-3 text-xs">
                    <a href={e.url} target="_blank" rel="noreferrer noopener" className="text-accent underline">{e.domain}</a>
                  </td>
                  <td className="py-2">
                    <button onClick={() => void removeEntry(e.id)} className="text-xs text-bad">삭제</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
