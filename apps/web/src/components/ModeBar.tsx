"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api-client";
import { useModeStore } from "@/store/mode-store";
import type { HealthInfo } from "@/shared/contracts";

/** 상단 바: 서버 상태 + 인터넷 연결 + 로컬/온라인 모드 전환 */
export function ModeBar() {
  const { mode, online, setMode, setOnline } = useModeStore();
  const [health, setHealth] = useState<HealthInfo | null | "error">(null);

  useEffect(() => {
    const sync = () => setOnline(navigator.onLine);
    sync();
    window.addEventListener("online", sync);
    window.addEventListener("offline", sync);
    const check = () => api.health().then((r) => setHealth(r.ok ? r.data : "error"));
    check();
    const timer = setInterval(check, 10_000); // AI 서버를 나중에 켜도 표시가 갱신되도록
    return () => {
      clearInterval(timer);
      window.removeEventListener("online", sync);
      window.removeEventListener("offline", sync);
    };
  }, [setOnline]);

  const serverLabel =
    health === null ? "확인 중…" : health === "error" ? "연결 실패" : `정상 (${health.backend === "internal" ? "Next.js 내부" : "메인 백엔드"})`;

  const ai = health && health !== "error" ? health.ai : null;
  const aiReady = Boolean(ai?.reachable && ai.ollamaReachable && ai.modelAvailable);
  const aiLabel =
    health === null
      ? "확인 중…"
      : !ai?.reachable
        ? "AI 서버 꺼짐 (npm run ai)"
        : !ai.ollamaReachable
          ? "Ollama 꺼짐"
          : !ai.modelAvailable
            ? `${ai.model} 미설치`
            : `${ai.model} 준비됨`;

  return (
    <header className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-4 py-3 sm:px-6">
      <div className="flex items-center gap-2">
        <span className="grid h-8 w-8 place-items-center rounded-lg bg-accent text-sm font-bold text-white">PV</span>
        <div>
          <h1 className="text-base font-semibold leading-tight">Photo &amp; Video Translator</h1>
          <p className="text-xs text-muted">사진·영상 속 텍스트와 음성을 번역합니다</p>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-3 text-xs">
        <Status label="서버" value={serverLabel} good={health !== null && health !== "error"} />
        <Status label="AI" value={aiLabel} good={aiReady} />
        <Status label="인터넷" value={online ? "연결됨" : "끊김"} good={online} />
        <div className="flex rounded-lg border border-line p-0.5" role="radiogroup" aria-label="동작 모드">
          {(["local", "online"] as const).map((m) => (
            <button
              key={m}
              role="radio"
              aria-checked={mode === m}
              disabled={m === "online" && !online}
              onClick={() => setMode(m)}
              className={`rounded-md px-3 py-1 font-medium transition disabled:cursor-not-allowed disabled:opacity-40 ${
                mode === m ? "bg-accent text-white" : "text-muted hover:text-fg"
              }`}
            >
              {m === "local" ? "로컬 모드" : "온라인 모드"}
            </button>
          ))}
        </div>
      </div>
    </header>
  );
}

function Status({ label, value, good }: { label: string; value: string; good: boolean }) {
  return (
    <span className="flex items-center gap-1.5 text-muted">
      <span className={`h-2 w-2 rounded-full ${good ? "bg-ok" : "bg-bad"}`} />
      {label}: <span className="text-fg">{value}</span>
    </span>
  );
}
