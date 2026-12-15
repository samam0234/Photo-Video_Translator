"""작업(Job) 관리 — 요청을 오래 붙잡지 않고, 백그라운드에서 순서대로 끝까지 처리한다.

흐름: 작업 생성(submit) → 대기열(queue) → 작업자(worker)가 하나씩 실행 → 상태 조회 → 결과 파일 다운로드
작업에는 시간 제한이 없다. 실패하지 않는 한 끝날 때까지 실행된다.

상태는 작업 폴더의 job.json 에 남긴다. AI 서버를 다시 켜면 완료·실패 작업은 그대로 조회되고,
대기·실행 중이던 작업은 원본 파일이 있으면 처음부터 다시 실행한다.
"""
import asyncio
import json
import logging
import re
import time
import traceback
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Awaitable, Callable

from .config import settings

log = logging.getLogger("ai-server.jobs")
_JOB_ID = re.compile(r"[0-9a-f]{32}")
_RESUME_NOTICE = "서버가 다시 시작되어 이 작업을 처음부터 다시 실행합니다."
VIDEO_TARGETS = ("audio", "onscreen")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def parse_targets(kind: str, raw: str | None) -> list[str]:
    """영상은 audio(음성)·onscreen(내부 텍스트) 중 고른 것만. 사진은 대상이 없다."""
    if kind != "video":
        return []
    picked: list[str] = []
    for piece in (raw if raw is not None else "audio").split(","):
        name = piece.strip()
        if not name:
            continue
        if name not in VIDEO_TARGETS or name in picked:
            if name not in VIDEO_TARGETS:
                raise ValueError(name)
            continue
        picked.append(name)
    if not picked:
        raise ValueError("empty")
    return picked


def parse_infer_speed(raw: str | float | None) -> float:
    """1.5만 빠른 추론이다. 그 외는 기본 속도."""
    try:
        value = float(raw) if raw is not None else 1.0
    except (TypeError, ValueError):
        return 1.0
    return 1.5 if value == 1.5 else 1.0


def targets_from_snapshot(data: dict) -> list[str]:
    raw = data.get("targets")
    if isinstance(raw, list):
        return [item for item in raw if item in VIDEO_TARGETS]
    if data.get("kind") == "video":
        return ["audio"]
    return []


@dataclass
class Job:
    kind: str  # "image" | "video" | "learn"(웹 언어 학습)
    file_name: str
    source_lang: str
    target_lang: str
    mode: str = "local"  # local | online (online 은 API 가 끊기면 로컬로 자동 전환)
    targets: list[str] = field(default_factory=list)  # video: audio, onscreen. image 는 비움
    infer_speed: float = 1.0  # 1 또는 1.5. 1.5는 같은 모델의 프롬프트 묶음만 키운다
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
    # 번역에 참고한 용어집 (웹에서 배운 표현). 저장소에 쓰지 않고 이 작업에서만 쓴다
    lexicon_hint: str | None = None
    lexicon_used: int = 0

    @property
    def dir(self) -> Path:
        return settings.data_dir / "jobs" / self.id

    def set_stage(self, stage: str, label: str, current: int | None = None, total: int | None = None):
        self.stage, self.stage_label = stage, label
        self.progress = (current, total) if total else None
        self.save()

    def add_token(self):
        self.tokens += 1

    def set_notice(self, text: str | None):
        self.notice = text
        self.save()

    def switch_to_local(self, reason: str):
        """온라인 API 가 끊겼을 때 호출 — 이후 이 작업은 끝까지 로컬 LLM 으로 처리한다."""
        if self.fallback is None:
            self.fallback = {"from": "online", "to": "local", "reason": reason, "at": _now_iso()}
            self.save()

    def add_file(self, name: str, label: str, mime: str):
        path = self.dir / name
        self.files.append({"name": name, "label": label, "mime": mime, "size": path.stat().st_size})
        self.save()

    def snapshot(self) -> dict:
        return {
            "id": self.id,
            "kind": self.kind,
            "fileName": self.file_name,
            "sourceLang": self.source_lang,
            "targetLang": self.target_lang,
            "mode": self.mode,
            "targets": self.targets,
            "inferSpeed": self.infer_speed,
            "status": self.status,
            "stage": self.stage,
            "stageLabel": self.stage_label,
            "progress": list(self.progress) if self.progress else None,
            "tokens": self.tokens,
            "notice": self.notice,
            "fallback": self.fallback,
            "engines": self.engines,
            "createdAt": self.created_at,
            "startedAt": self.started_at,
            "finishedAt": self.finished_at,
            "result": self.result,
            "files": self.files,
            "error": self.error,
            "lexiconUsed": self.lexicon_used,
            "inputName": self.input_path.name if self.input_path else None,
        }

    def save(self):
        """job.json 을 원자적으로 갈아끼운다. 저장 실패가 작업 자체를 실패시키지는 않는다."""
        try:
            self.dir.mkdir(parents=True, exist_ok=True)
            target = self.dir / "job.json"
            tmp = self.dir / "job.json.tmp"
            tmp.write_text(json.dumps(self.snapshot(), ensure_ascii=False, indent=2), encoding="utf-8")
            tmp.replace(target)
        except OSError:
            log.exception("job %s save failed", self.id)

    @classmethod
    def from_snapshot(cls, data: dict, directory: Path) -> "Job":
        progress = data.get("progress")
        job = cls(
            kind=data["kind"],
            file_name=data.get("fileName") or "upload",
            source_lang=data.get("sourceLang") or "auto",
            target_lang=data.get("targetLang") or "ko",
            mode=data.get("mode") if data.get("mode") in ("local", "online") else "local",
            id=directory.name,
            status=data.get("status") if data.get("status") in ("queued", "running", "done", "failed") else "failed",
            stage=data.get("stage") or "failed",
            stage_label=data.get("stageLabel") or "",
            progress=(int(progress[0]), int(progress[1])) if isinstance(progress, list) and len(progress) == 2 else None,
            tokens=int(data.get("tokens") or 0),
            notice=data.get("notice"),
            fallback=data.get("fallback") if isinstance(data.get("fallback"), dict) else None,
            engines=data.get("engines") if isinstance(data.get("engines"), dict) else {},
            created_at=data.get("createdAt") or _now_iso(),
            started_at=data.get("startedAt"),
            finished_at=data.get("finishedAt"),
            result=data.get("result") if isinstance(data.get("result"), dict) else None,
            files=data.get("files") if isinstance(data.get("files"), list) else [],
            error=data.get("error"),
            lexicon_used=int(data.get("lexiconUsed") or 0),
        )
        job.targets = targets_from_snapshot(data)
        job.infer_speed = parse_infer_speed(data.get("inferSpeed"))
        input_name = data.get("inputName")
        safe_name = (
            isinstance(input_name, str)
            and input_name not in ("", ".", "..")
            and "/" not in input_name
            and "\\" not in input_name
        )
        if safe_name and (directory / input_name).is_file():
            job.input_path = directory / input_name
        else:
            found = sorted(p for p in directory.glob("input*") if p.is_file())
            job.input_path = found[0] if found else None
        return job

    def to_dict(self, queue_position: int | None = None) -> dict:
        elapsed = self._elapsed_sec()
        return {
            "id": self.id,
            "kind": self.kind,
            "fileName": self.file_name,
            "sourceLang": self.source_lang,
            "targetLang": self.target_lang,
            "mode": self.mode,
            "targets": self.targets,
            "inferSpeed": self.infer_speed,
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
            "lexiconUsed": self.lexicon_used,
        }

    def _elapsed_sec(self) -> float:
        if self._t0 is not None:
            return round((self._t1 or time.monotonic()) - self._t0, 1)
        if not self.started_at:
            return 0.0
        try:
            start = datetime.fromisoformat(self.started_at)
            end = datetime.fromisoformat(self.finished_at) if self.finished_at else datetime.now(timezone.utc)
            return round(max(0.0, (end - start).total_seconds()), 1)
        except ValueError:
            return 0.0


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
        job.save()

    def load_persisted(self):
        """data/jobs/*/job.json 을 읽어 메모리에 올린다. 끝나지 않은 작업은 다시 대기열에 넣는다."""
        root = settings.data_dir / "jobs"
        if not root.is_dir():
            return
        resume: list[Job] = []
        loaded = 0
        for path in sorted(root.glob("*/job.json")):
            folder = path.parent
            if not _JOB_ID.fullmatch(folder.name):
                continue
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if not isinstance(data, dict) or data.get("kind") not in ("image", "video", "learn"):
                    raise ValueError("kind")
                job = Job.from_snapshot(data, folder)
            except (OSError, ValueError, TypeError, json.JSONDecodeError):
                log.exception("skip job %s", path)
                continue
            self.jobs[job.id] = job
            loaded += 1
            if job.status in ("queued", "running"):
                resume.append(job)
        resume.sort(key=lambda j: j.created_at)
        for job in resume:
            self._requeue(job)
        if loaded:
            log.info("loaded %d jobs, requeued %d", loaded, len(resume))

    def _requeue(self, job: Job):
        if job.input_path is None or not job.input_path.is_file():
            job.status, job.error = "failed", "원본 파일을 찾을 수 없어 다시 실행할 수 없습니다."
            job.started_at = job.started_at or _now_iso()
            job.finished_at = _now_iso()
            job.set_stage("failed", "실패")
            return
        job.status = "queued"
        job.stage, job.stage_label = "queued", "대기 중"
        job.progress = None
        job.tokens = 0
        job.result = None
        job.files = []
        job.error = None
        job.started_at = None
        job.finished_at = None
        job.notice = _RESUME_NOTICE
        job.save()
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
            job.save()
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
