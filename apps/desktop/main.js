/**
 * Photo Video Translator — 데스크톱 앱 메인 프로세스 (Electron)
 *
 * 로컬 LLM 은 내장하지 않는다 (용량·사양 문제로 취소).
 * 1) 빈 포트를 골라 AI 서버(ai-server.exe) → 웹 서버(Next.js standalone) 순서로 시작
 * 2) 창에 웹 화면을 띄움. 앱 종료 시 AI 서버·웹 서버를 모두 정리
 *
 * 기록·작업 결과는 %LOCALAPPDATA%\PhotoVideoTranslator 에만 저장한다 (로컬 모드: 기기 안에서만).
 */
const { app, BrowserWindow, ipcMain, shell, utilityProcess } = require("electron");
const { spawn, spawnSync } = require("node:child_process");
const fs = require("node:fs");
const net = require("node:net");
const path = require("node:path");

// PVT_APP_DIR: 시험용으로 설치 위치를 바꿀 때만 사용
const APP_DIR = process.env.PVT_APP_DIR || path.join(process.env.LOCALAPPDATA || app.getPath("userData"), "PhotoVideoTranslator");
const DIRS = {
  data: path.join(APP_DIR, "data"),
  logs: path.join(APP_DIR, "logs"),
};
const RES = app.isPackaged ? process.resourcesPath : path.join(__dirname, "stage");
const AI_EXE = path.join(RES, "ai-server", "ai-server.exe");
const WEB_SERVER = path.join(RES, "web", "server.js");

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
  const [aiPort, webPort] = [await freePort(), await freePort()];
  log(`ports ai=${aiPort} web=${webPort}`);

  status("AI 서버 시작 중…");
  aiProc = spawn(AI_EXE, [], {
    windowsHide: true,
    env: {
      ...process.env,
      AI_PORT: String(aiPort),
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
  fs.writeFileSync(path.join(DIRS.logs, "ports.json"), JSON.stringify({ aiPort, webPort }));
  return `http://127.0.0.1:${webPort}`;
}

function stopServers() {
  // 동기로 끝날 때까지 기다린다 (비동기면 앱이 먼저 끝나 하위 프로세스가 남을 수 있음)
  if (aiProc && aiProc.exitCode === null) {
    const r = spawnSync("taskkill", ["/PID", String(aiProc.pid), "/T", "/F"], { windowsHide: true, timeout: 15000 });
    log("taskkill ai-server", r.status);
  }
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
