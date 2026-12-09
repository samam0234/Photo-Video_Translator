"""내장 Ollama 실행 관리 — 데스크톱 앱(EXE)에 로컬 LLM 을 함께 넣기 위한 기반.

OLLAMA_BIN 이 설정되면(앱에 포함된 ollama.exe 경로) AI 서버가 직접 Ollama 를 띄운다.
- 시작 시 OLLAMA_URL 에 Ollama 가 이미 떠 있으면 그것을 그대로 쓴다 (사용자가 따로 설치한 Ollama 재사용).
- 없으면 내장 ollama.exe 를 `serve` 로 실행한다. 모델 폴더는 OLLAMA_MODELS_DIR (앱에 포함된 모델 위치).
- 감시(watchdog): 내장 Ollama 가 죽으면 자동으로 다시 띄운다 → "작업이 끝날 때까지 무제한 실행" 규칙 유지.
- AI 서버가 종료되면 내장 Ollama 도 함께 종료한다.

OLLAMA_BIN 이 없으면(개발 환경) 아무것도 하지 않는다. 사용자가 실행한 Ollama 를 쓴다.
"""
import asyncio
import logging
import os
import subprocess
from urllib.parse import urlparse

from .config import settings
from .ollama_client import ollama

log = logging.getLogger("ai-server.ollama-runtime")

WATCH_SEC = 5


class OllamaRuntime:
    def __init__(self):
        self.proc: subprocess.Popen | None = None
        self.restarts = 0
        self._task: asyncio.Task | None = None

    @property
    def enabled(self) -> bool:
        return settings.ollama_bin is not None

    def _spawn(self):
        url = urlparse(settings.ollama_url)
        env = os.environ.copy()
        env["OLLAMA_HOST"] = f"{url.hostname}:{url.port or 11434}"
        if settings.ollama_models_dir:
            env["OLLAMA_MODELS"] = str(settings.ollama_models_dir)
        log_file = (settings.data_dir / "ollama.log").open("ab")
        self.proc = subprocess.Popen(
            [str(settings.ollama_bin), "serve"],
            env=env,
            stdout=log_file,
            stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        log.info("내장 Ollama 실행: pid=%s host=%s models=%s", self.proc.pid, env["OLLAMA_HOST"], env.get("OLLAMA_MODELS", "(기본)"))

    async def _watch(self):
        while True:
            try:
                if not (await ollama.status())["reachable"]:
                    if self.proc is None or self.proc.poll() is not None:
                        if self.proc is not None:
                            self.restarts += 1
                            log.warning("내장 Ollama 종료 감지(code=%s) → 다시 실행 (%d회째)", self.proc.returncode, self.restarts)
                        self._spawn()
            except Exception:  # 감시는 절대 멈추지 않는다
                log.exception("내장 Ollama 감시 중 오류")
            await asyncio.sleep(WATCH_SEC)

    def start(self):
        if not self.enabled:
            return
        if not settings.ollama_bin.exists():
            log.error("OLLAMA_BIN 경로에 파일이 없습니다: %s", settings.ollama_bin)
            return
        self._task = asyncio.create_task(self._watch())

    def stop(self):
        if self._task:
            self._task.cancel()
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.kill()

    def status(self) -> dict:
        running = self.proc is not None and self.proc.poll() is None
        return {"managed": self.enabled, "running": running, "pid": self.proc.pid if running else None, "restarts": self.restarts}


runtime = OllamaRuntime()
