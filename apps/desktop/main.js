/**
 * Photo Video Translator — 데스크톱 앱 메인 프로세스 (Electron)
 *
 * 1) 첫 실행: 런타임 팩(Ollama)·모델 팩(gemma4:e4b)을 찾아 설치 (배포 방식 A, Docs/Architecture/desktop-bundle.md)
 * 2) 실행: 빈 포트를 골라 AI 서버(ai-server.exe, 내장 Ollama 를 직접 띄움) → 웹 서버(Next.js standalone) 순서로 시작
 * 3) 창에 웹 화면을 띄움. 앱 종료 시 AI 서버·Ollama·웹 서버를 모두 정리
 *
 * 큰 파일(모델·Ollama)은 %LOCALAPPDATA%\PhotoVideoTranslator 에 설치한다 (Roaming 폴더에 넣지 않음).
 */
const { app, BrowserWindow, dialog, ipcMain, shell, utilityProcess } = require("electron");
const { spawn, spawnSync } = require("node:child_process");
const fs = require("node:fs");
const net = require("node:net");
const path = require("node:path");
const readline = require("node:readline");

// PVT_APP_DIR: 시험용으로 설치 위치를 바꿀 때만 사용
const APP_DIR = process.env.PVT_APP_DIR || path.join(process.env.LOCALAPPDATA || app.getPath("userData"), "PhotoVideoTranslator");
const DIRS = {
  ollama: path.join(APP_DIR, "ollama"),
  models: path.join(APP_DIR, "models"),
  data: path.join(APP_DIR, "data"),
  logs: path.join(APP_DIR, "logs"),
};
const RES = app.isPackaged ? process.resourcesPath : path.join(__dirname, "stage");
const AI_EXE = path.join(RES, "ai-server", "ai-server.exe");
const WEB_SERVER = path.join(RES, "web", "server.js");
const RUNTIME_PACK = "ollama-runtime";

let win = null;
let aiProc = null;
let webProc = null;
let quitting = false;

// ------------------------------------------------------------------ 로그
fs.mkdirSync(DIRS.logs, { recursive: true });
const logFile = fs.createWriteStream(path.join(DIRS.logs, "main.log"), { flags: "a" });
function log(...args) {
  const line = `[${new Date().toISOString()}] ${args.join(" ")}`;
  logFile.write(line + "\n");
  if (!app.isPackaged) console.log(line);
}
function pipeLog(stream, name) {
  if (!stream) return;
  const out = fs.createWriteStream(path.join(DIRS.logs, `${name}.log`), { flags: "a" });
  stream.pipe(out);
}

// ------------------------------------------------------------------ 화면(설치·시작 상태)
function send(channel, payload) {
  if (win && !win.isDestroyed()) win.webContents.send(channel, payload);
}
function status(text, extra = {}) {
  log("status:", text);
  send("status", { text, ...extra });
}

// ------------------------------------------------------------------ 팩 찾기·설치
const readJson = (p) => JSON.parse(fs.readFileSync(p, "utf-8"));

function installedMarker(dir, kind) {
  if (!fs.existsSync(dir)) return null;
  const f = fs.readdirSync(dir).find((n) => n.startsWith(".installed-") && n.endsWith(".json"));
  if (!f) return null;
  const m = readJson(path.join(dir, f));
  return kind === "runtime" ? (m.name === RUNTIME_PACK ? m : null) : m.kind === "model" ? m : null;
}

function isInstalled() {
  return Boolean(
    installedMarker(DIRS.ollama, "runtime") &&
      installedMarker(DIRS.models, "model") &&
      fs.existsSync(path.join(DIRS.ollama, "ollama.exe")),
  );
}

/** 팩을 찾을 후보 폴더: 환경변수 → 설치 프로그램이 실행된 폴더 → 앱 폴더 → 다운로드 폴더 */
function candidateDirs() {
  const dirs = [];
  if (process.env.PVT_PACK_DIR) dirs.push(process.env.PVT_PACK_DIR);
  const src = path.join(path.dirname(app.getPath("exe")), "pack-source.txt"); // installer.nsh 가 기록
  if (fs.existsSync(src)) dirs.push(fs.readFileSync(src, "utf-8").trim());
  dirs.push(path.dirname(app.getPath("exe")));
  try {
    dirs.push(app.getPath("downloads"));
  } catch {
    /* 없음 */
  }
  return [...new Set(dirs.filter(Boolean))];
}

function findPacks(dir) {
  if (!dir || !fs.existsSync(dir)) return null;
  let runtime = null;
  let model = null;
  for (const n of fs.readdirSync(dir).filter((x) => x.endsWith(".pack.json"))) {
    try {
      const idx = readJson(path.join(dir, n));
      if (idx.name === RUNTIME_PACK) runtime = path.join(dir, n);
      else if (idx.kind === "model") model = path.join(dir, n);
    } catch {
      /* 잘못된 파일은 무시 */
    }
  }
  return runtime && model ? { dir, runtime, model } : null;
}

function installPack(indexPath, to, label) {
  return new Promise((resolve, reject) => {
    log("install", indexPath, "->", to);
    const p = spawn(AI_EXE, ["packs", "install", indexPath, "--to", to, "--json"], { windowsHide: true });
    let lastError = null;
    pipeLog(p.stderr, "pack-install");
    readline.createInterface({ input: p.stdout }).on("line", (line) => {
      let msg;
      try {
        msg = JSON.parse(line);
      } catch {
        return;
      }
      if (msg.type === "progress") send("progress", { label, done: msg.done, total: msg.total });
      if (msg.type === "error") lastError = msg.message;
    });
    p.on("error", reject);
    p.on("exit", (code) => (code === 0 ? resolve() : reject(new Error(lastError || `팩 설치 실패 (code ${code})`))));
  });
}

async function setupFlow() {
  if (isInstalled()) return;
  status("로컬 AI(런타임 팩·모델 팩)를 찾는 중…");
  let found = null;
  for (const d of candidateDirs()) {
    found = findPacks(d);
    if (found) break;
  }
  while (!found) {
    send("need-folder", {
      searched: candidateDirs(),
      message:
        "런타임 팩(ollama-runtime.pack.json)과 모델 팩(gemma4-e4b.pack.json)을 찾지 못했습니다. 다운로드한 팩 파일이 있는 폴더를 선택하세요.",
    });
    const dir = await new Promise((resolve) => ipcMain.once("folder-chosen", (_e, d) => resolve(d)));
    found = findPacks(dir);
    if (!found) status(`선택한 폴더에 팩이 모두 있지 않습니다: ${dir}`, { error: true });
  }
  status(`팩 폴더: ${found.dir}`);
  await installPack(found.runtime, DIRS.ollama, "Ollama 런타임 설치");
  await installPack(found.model, DIRS.models, "AI 모델 설치");
  status("설치 완료. 이제 팩 파일은 지워도 됩니다.");
}

// ------------------------------------------------------------------ 서버 시작
function freePort() {
  return new Promise((resolve, reject) => {
    const s = net.createServer();
    s.once("error", reject);
    s.listen(0, "127.0.0.1", () => {
      const { port } = s.address();
      s.close(() => resolve(port));
    });
  });
}

async function waitFor(url, label) {
  for (;;) {
    if (quitting) throw new Error("종료 중");
    try {
      const r = await fetch(url, { signal: AbortSignal.timeout(3000) });
      if (r.ok) return;
    } catch {
      /* 아직 준비 안 됨 */
    }
    status(label);
    await new Promise((r) => setTimeout(r, 700));
  }
}

async function startServers() {
  killBundledOllama(); // 지난번 비정상 종료로 남은 내장 Ollama 정리 (포트·파일 잠금 방지)
  const [aiPort, webPort, ollamaPort] = [await freePort(), await freePort(), await freePort()];
  const model = installedMarker(DIRS.models, "model")?.meta?.model || "gemma4:e4b";
  log(`ports ai=${aiPort} web=${webPort} ollama=${ollamaPort} model=${model}`);

  status("AI 서버 시작 중…");
  aiProc = spawn(AI_EXE, [], {
    windowsHide: true,
    env: {
      ...process.env,
      AI_PORT: String(aiPort),
      OLLAMA_BIN: path.join(DIRS.ollama, "ollama.exe"),
      OLLAMA_MODELS_DIR: DIRS.models,
      OLLAMA_URL: `http://127.0.0.1:${ollamaPort}`,
      LOCAL_MODEL: model,
      DATA_DIR: DIRS.data,
    },
  });
  pipeLog(aiProc.stdout, "ai-server");
  pipeLog(aiProc.stderr, "ai-server");
  aiProc.on("exit", (code) => {
    log("ai-server exit", code);
    if (!quitting) status("AI 서버가 종료되었습니다. 앱을 다시 실행하세요.", { error: true });
  });

  status("화면 서버 시작 중…");
  webProc = utilityProcess.fork(WEB_SERVER, [], {
    cwd: path.dirname(WEB_SERVER),
    stdio: "pipe",
    serviceName: "next-server",
    env: { ...process.env, PORT: String(webPort), HOSTNAME: "127.0.0.1", AI_SERVER_URL: `http://127.0.0.1:${aiPort}`, NODE_ENV: "production" },
  });
  pipeLog(webProc.stdout, "web-server");
  pipeLog(webProc.stderr, "web-server");
  webProc.on("exit", (code) => log("web-server exit", code));

  await waitFor(`http://127.0.0.1:${aiPort}/health`, "AI 서버 준비 중…");
  await waitFor(`http://127.0.0.1:${webPort}/api/health`, "화면 준비 중…");
  // 모델이 실제로 쓸 수 있게 될 때까지 기다린다 (내장 Ollama 첫 실행은 수 초 걸림)
  for (;;) {
    const h = await fetch(`http://127.0.0.1:${aiPort}/health`).then((r) => r.json()).catch(() => null);
    if (h?.data?.ollama?.modelAvailable) break;
    status("로컬 AI 모델 불러오는 중…");
    await new Promise((r) => setTimeout(r, 1000));
  }
  fs.writeFileSync(path.join(DIRS.logs, "ports.json"), JSON.stringify({ aiPort, webPort, ollamaPort }));
  return `http://127.0.0.1:${webPort}`;
}

/** 앱 설치 폴더(DIRS.ollama)에서 실행 중인 Ollama·llama-server 만 종료한다. 사용자가 따로 설치한 Ollama 는 건드리지 않는다. */
function killBundledOllama() {
  const dir = DIRS.ollama.replace(/'/g, "''");
  spawnSync(
    "powershell.exe",
    ["-NoProfile", "-NonInteractive", "-Command",
      `Get-Process ollama,llama-server -ErrorAction SilentlyContinue | Where-Object { $_.Path -and $_.Path.StartsWith('${dir}', 'OrdinalIgnoreCase') } | Stop-Process -Force`],
    { windowsHide: true, timeout: 15000 },
  );
}

function stopServers() {
  // AI 서버가 띄운 내장 Ollama(+llama-server)까지 프로세스 트리째 종료.
  // 비동기로 부르면 앱이 먼저 끝나 Ollama 가 남는 경우가 있어 끝날 때까지 기다린다.
  if (aiProc && aiProc.exitCode === null) {
    const r = spawnSync("taskkill", ["/PID", String(aiProc.pid), "/T", "/F"], { windowsHide: true, timeout: 15000 });
    log("taskkill ai-server", r.status);
  }
  killBundledOllama(); // 트리에서 빠진 프로세스까지 정리
  if (webProc) webProc.kill();
}

// ------------------------------------------------------------------ 창
function createWindow() {
  win = new BrowserWindow({
    width: 1280,
    height: 860,
    title: "Photo Video Translator",
    show: false,
    webPreferences: { preload: path.join(__dirname, "preload.js"), contextIsolation: true, nodeIntegration: false, sandbox: true },
  });
  win.setMenuBarVisibility(false);
  win.once("ready-to-show", () => win.show());
  // 외부 링크는 기본 브라우저로
  win.webContents.setWindowOpenHandler(({ url }) => {
    if (/^https?:/.test(url)) shell.openExternal(url);
    return { action: "deny" };
  });
  win.loadFile(path.join(__dirname, "setup.html"));
}

ipcMain.handle("choose-folder", async () => {
  const r = await dialog.showOpenDialog(win, { title: "팩 파일이 있는 폴더 선택", properties: ["openDirectory"] });
  return r.canceled ? null : r.filePaths[0];
});
ipcMain.on("open-logs", () => shell.openPath(DIRS.logs));

if (!app.requestSingleInstanceLock()) {
  app.quit();
} else {
  app.on("second-instance", () => {
    if (win) {
      if (win.isMinimized()) win.restore();
      win.focus();
    }
  });

  app.whenReady().then(async () => {
    log("app start", app.getVersion(), "packaged=", app.isPackaged, "res=", RES);
    createWindow();
    await new Promise((r) => win.webContents.once("did-finish-load", r));
    try {
      await setupFlow();
      const url = await startServers();
      log("ready", url);
      await win.loadURL(url);
    } catch (e) {
      log("error", e.stack || e.message);
      if (!quitting) status(`오류: ${e.message}`, { error: true });
    }
  });

  app.on("before-quit", () => {
    quitting = true;
    stopServers();
  });
  app.on("window-all-closed", () => app.quit());
}
