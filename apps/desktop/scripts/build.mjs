/**
 * 데스크톱 앱 빌드 (루트에서 npm run desktop:* 로 실행)
 *
 *   stage      웹(Next.js standalone) + AI 서버(ai-server.exe)를 apps/desktop/stage 로 모음
 *   dir        stage + 설치 없이 실행 가능한 폴더 (dist/win-unpacked)
 *   installer  stage + NSIS 설치 파일 (dist/release/PhotoVideoTranslator-Setup-<버전>.exe)
 *   packs      런타임 팩 + 모델 팩을 dist/release 에 만듦 (배포 방식 A)
 *
 * 폴더 경로에 & 가 있어 .bin 실행 파일(cmd)을 쓰지 않고 node/python 을 직접 실행한다.
 */
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const DESKTOP = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const ROOT = path.resolve(DESKTOP, "../..");
const WEB = path.join(ROOT, "apps/web");
const AI = path.join(ROOT, "apps/ai-server");
const PY = path.join(AI, ".venv/Scripts/python.exe");
const STAGE = path.join(DESKTOP, "stage");
const RELEASE = path.join(DESKTOP, "dist/release");

function run(cmd, args, cwd) {
  console.log(`\n▶ ${path.basename(cmd)} ${args.join(" ")}  (${path.relative(ROOT, cwd) || "."})`);
  const r = spawnSync(cmd, args, { cwd, stdio: "inherit", env: { ...process.env, PYTHONIOENCODING: "utf-8" } });
  if (r.status !== 0) {
    console.error(`실패: ${cmd} (code ${r.status})`);
    process.exit(r.status ?? 1);
  }
}

function copy(from, to) {
  fs.rmSync(to, { recursive: true, force: true });
  fs.cpSync(from, to, { recursive: true });
}

function stage() {
  if (!fs.existsSync(PY)) {
    console.error("AI 서버 가상환경이 없습니다. 루트에서 npm run ai:setup 을 먼저 실행하세요.");
    process.exit(1);
  }
  // 1) 웹: Next.js standalone 빌드 → server.js + 필요한 node_modules + 정적 파일
  run(process.execPath, [path.join(WEB, "node_modules/next/dist/bin/next"), "build"], WEB);
  const web = path.join(STAGE, "web");
  copy(path.join(WEB, ".next/standalone"), web);
  fs.cpSync(path.join(WEB, ".next/static"), path.join(web, ".next/static"), { recursive: true });
  fs.cpSync(path.join(WEB, "public"), path.join(web, "public"), { recursive: true });
  for (const f of fs.readdirSync(web).filter((n) => n.startsWith(".env"))) fs.rmSync(path.join(web, f)); // 비밀 값 유출 방지

  // 2) AI 서버: PyInstaller 로 ai-server.exe (+ ffmpeg)
  run(PY, ["-m", "pip", "install", "-q", "-r", "requirements-build.txt"], AI);
  run(PY, ["build_exe.py"], AI);
  copy(path.join(AI, "build/dist/ai-server"), path.join(STAGE, "ai-server"));
  console.log(`\n✔ stage 완료: ${STAGE}`);
}

function builder(target) {
  // target: "dir" | "nsis" (electron-builder 는 --win <대상> 형식)
  run(process.execPath, [path.join(DESKTOP, "node_modules/electron-builder/cli.js"), "--win", target, "--x64"], DESKTOP);
}

function packs() {
  const ollamaDir = process.env.OLLAMA_DIR || path.join(process.env.LOCALAPPDATA, "Programs/Ollama");
  const model = process.env.PACK_MODEL || "gemma4:e4b";
  fs.mkdirSync(RELEASE, { recursive: true });
  run(PY, ["-m", "app.packs", "build-dir", ollamaDir, "--name", "ollama-runtime",
    "--exclude", "ollama app.exe", "--exclude", "unins*", "--exclude", "app.ico", "--out", RELEASE], AI);
  run(PY, ["-m", "app.packs", "build-model", model, "--out", RELEASE], AI);
  console.log(`\n✔ 팩 완료: ${RELEASE}`);
}

const mode = process.argv[2];
if (mode === "stage") stage();
else if (mode === "dir") {
  stage();
  builder("dir");
  console.log(`\n✔ 실행 폴더: ${path.join(DESKTOP, "dist/win-unpacked")}`);
} else if (mode === "installer") {
  if (!process.argv.includes("--skip-stage")) stage();
  builder("nsis");
  fs.mkdirSync(RELEASE, { recursive: true });
  for (const f of fs.readdirSync(path.join(DESKTOP, "dist")).filter((n) => n.endsWith(".exe"))) {
    fs.copyFileSync(path.join(DESKTOP, "dist", f), path.join(RELEASE, f));
  }
  console.log(`\n✔ 설치 파일: ${RELEASE} (팩은 npm run desktop:packs 로 같은 폴더에 만든다)`);
} else if (mode === "packs") packs();
else {
  console.log("사용: node scripts/build.mjs <stage|dir|installer|packs>");
  process.exit(1);
}
