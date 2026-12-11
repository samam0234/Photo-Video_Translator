import Link from "next/link";
import { ModeBar } from "@/components/ModeBar";
import { Translator } from "@/components/Translator";

export default function Home() {
  return (
    <div className="flex min-h-full flex-1 flex-col">
      <ModeBar />
      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6 sm:px-6">
        <Translator />
      </main>
      <footer className="border-t border-line px-4 py-3 text-center text-xs text-muted sm:px-6">
        MVP 뼈대 · 데스크톱 앱(EXE) 다운로드는 Phase 2 에서 제공 예정 ·{" "}
        <Link href="/learn" className="underline">웹 언어 학습(운영자)</Link>
      </footer>
    </div>
  );
}
