"""작업(Job) 관리 — 요청을 오래 붙잡지 않고, 백그라운드에서 순서대로 끝까지 처리한다.

흐름: 작업 생성(submit) → 대기열(queue) → 작업자(worker)가 하나씩 실행 → 상태 조회 → 결과 파일 다운로드
작업에는 시간 제한이 없다. 실패하지 않는 한 끝날 때까지 실행된다.
"""
import asyncio
import logging
import time
import traceback
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Awaitable, Callable

from .config import settings

log = logging.getLogger("ai-server.jobs")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class Job:
    kind: str  # "image" | "video"
    file_name: str
    source_lang: str
    target_lang: str
    mode: str = "local"  # local | online (online 은 API 가 끊기면 로컬로 자동 전환)
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    status: str = "queued"  # queued | running | done | failed
    stage: str = "queued"
    stage_label: str = "대기 중"
    progress: tuple[int, int] | None = None
    tokens: int = 0  # 모델이 지금까지 생성한 토큰 수 (진행 중임을 보여줌)
    notice: str | None = None  # 진행 중 안내 (예: Ollama 재연결 대기)
    fallback: dict | None = None  # 온라인 → 로컬 전환 기록 {from, to, reason, at}
    engines: dict = field(default_factory=dict)  # 실제 처리한 엔진 {"recognizer": ..., "translator": ...}
    created_at: str = field(default_factory=_now_iso)
    started_at: str | None = None
    finished_at: str | None = None
    _t0: float | None = None
    _t1: float | None = None
    result: dict | None = None
    files: list[dict] = field(default_factory=list)
    error: str | None = None
    input_path: Path | None = None

    @property
    def dir(self) -> Path:
        return settings.data_dir / "jobs" / self.id

    def set_stage(self, stage: str, label: str, current: int | None = None, total: int | None = None):
        self.stage, self.stage_label = stage, label
        self.progress = (current, total) if total else None

    def add_token(self):
        self.tokens += 1

    def set_notice(self, text: str | None):
        self.notice = text

    def switch_to_local(self, reason: str):
        """온라인 API 가 끊겼을 때 호출 — 이후 이 작업은 끝까지 로컬 LLM 으로 처리한다."""
        if self.fallback is None:
            self.fallback = {"from": "online", "to": "local", "reason": reason, "at": _now_iso()}

    def add_file(self, name: str, label: str, mime: str):
        path = self.dir / name
        self.files.append({"name": name, "label": label, "mime": mime, "size": path.stat().st_size})

    def to_dict(self, queue_position: int | None = None) -> dict:
        elapsed = 0.0
        if self._t0:
            elapsed = (self._t1 or time.monotonic()) - self._t0
        return {
            "id": self.id,
            "kind": self.kind,
            "fileName": self.file_name,
            "sourceLang": self.source_lang,
            "targetLang": self.target_lang,
            "mode": self.mode,
            "fallback": self.fallback,
            "status": self.status,
            "stage": self.stage,
            "stageLabel": self.stage_label,
            "progress": {"current": self.progress[0], "total": self.progress[1]} if self.progress else None,
            "tokens": self.tokens,
            "notice": self.notice,
            "queuePosition": queue_position,
            "createdAt": self.created_at,
            "startedAt": self.started_at,
            "finishedAt": self.finished_at,
            "elapsedSec": round(elapsed, 1),
            "result": self.result,
            "files": self.files,
            "error": self.error,
        }


Pipeline = Callable[[Job], Awaitable[None]]


class JobManager:
    def __init__(self):
        self.jobs: dict[str, Job] = {}
        self._waiting: list[str] = []
        self._queue: asyncio.Queue[str] = asyncio.Queue()
        self._pipelines: dict[str, Pipeline] = {}

    def register(self, kind: str, pipeline: Pipeline):
        self._pipelines[kind] = pipeline

    def submit(self, job: Job):
        self.jobs[job.id] = job
        self._waiting.append(job.id)
        self._queue.put_nowait(job.id)

    def queue_position(self, job: Job) -> int | None:
        return self._waiting.index(job.id) + 1 if job.id in self._waiting else None

    async def worker(self):
        """작업을 하나씩 끝까지 실행한다 (로컬 GPU 과부하 방지). 시간 제한 없음."""
        while True:
            job_id = await self._queue.get()
            self._waiting.remove(job_id)
            job = self.jobs[job_id]
            job.status, job.started_at, job._t0 = "running", _now_iso(), time.monotonic()
            log.info("job %s start (%s %s)", job.id, job.kind, job.file_name)
            try:
                await self._pipelines[job.kind](job)
                job.status = "done"
                job.set_stage("done", "완료")
            except Exception as exc:  # 실패해도 서버(작업자)는 계속 동작
                log.error("job %s failed\n%s", job.id, traceback.format_exc())
                job.status, job.error = "failed", str(exc) or exc.__class__.__name__
                job.set_stage("failed", "실패")
            finally:
                job.finished_at, job._t1 = _now_iso(), time.monotonic()
                log.info("job %s %s in %.1fs", job.id, job.status, job._t1 - job._t0)
                self._queue.task_done()


jobs = JobManager()
