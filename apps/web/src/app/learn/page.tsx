import Link from "next/link";
import { LanguageLearning } from "@/components/LanguageLearning";

export const metadata = { title: "웹 언어 학습 · Photo & Video Translator" };

/** 운영자 화면: 허용 사이트에서 언어 표현을 배워 번역 품질을 높인다 */
export default function LearnPage() {
  return (
    <div className="flex min-h-full flex-1 flex-col">
      <header className="flex items-center justify-between border-b border-line px-4 py-3 sm:px-6">
        <div>
          <h1 className="text-base font-semibold">웹 언어 학습 (운영자)</h1>
          <p className="text-xs text-muted">허용한 사이트에서 실제 표현을 배워 번역에 참고합니다</p>
        </div>
        <Link href="/" className="text-sm text-accent underline">번역 화면으로</Link>
      </header>
      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6 sm:px-6">
        <LanguageLearning />
      </main>
    </div>
  );
}
