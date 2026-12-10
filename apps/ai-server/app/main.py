"""FastAPI AI 서버 진입점.

실행 (루트에서): npm run ai   →  http://127.0.0.1:8000  (API 문서: /docs)

모든 응답은 Next.js 와 같은 봉투 형식: {"ok": true, "data": ...} / {"ok": false, "error": {"code", "message"}}
"""
import asyncio
import logging
import re
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, Form, Header, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse

from .config import settings
from .jobs import Job, jobs, parse_targets
from .cloud_client import cloud
from .ollama_client import ollama
from .pipelines import image_pipeline, video_pipeline

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

jobs.register("image", image_pipeline)
jobs.register("video", video_pipeline)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    jobs.load_persisted()
    worker = asyncio.create_task(jobs.worker())
    yield
    worker.cancel()


app = FastAPI(title="Photo & Video Translator — AI Server", version="0.1.0", lifespan=lifespan)


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str):
        self.status, self.code, self.message = status, code, message


@app.exception_handler(ApiError)
async def _api_error(_req: Request, exc: ApiError):
    return JSONResponse({"ok": False, "error": {"code": exc.code, "message": exc.message}}, status_code=exc.status)


def ok(data, status: int = 200):
    return JSONResponse({"ok": True, "data": data}, status_code=status)


def _size_label(mb: int) -> str:
    if mb >= 1024 and mb % 1024 == 0:
        return f"{mb // 1024}GB"
    return f"{mb}MB"


ACCEPT = {
    "image": lambda m: m.startswith("image/"),
    "video": lambda m: m.startswith("video/") or m.startswith("audio/"),
}


@app.get("/health")
async def health():
    return ok({
        "status": "ok",
        "model": settings.local_model,
        "ollama": await ollama.status(),
        "cloud": cloud.status(),
        "queue": sum(1 for j in jobs.jobs.values() if j.status in ("queued", "running")),
    })


@app.post("/jobs/{kind}", status_code=202)
async def create_job(
    kind: str,
    file: UploadFile = File(...),
    sourceLang: str = Form("auto"),
    targetLang: str = Form("ko"),
    targets: str = Form("audio"),
    mode: str = Header("local", alias="x-app-mode"),
):
    if kind not in ACCEPT:
        raise ApiError(404, "BAD_REQUEST", f"알 수 없는 종류: {kind}")
    mime = file.content_type or ""
    if not ACCEPT[kind](mime):
        raise ApiError(415, "UNSUPPORTED_MEDIA", f"지원하지 않는 파일 형식입니다: {mime or '알 수 없음'}")
    if mode not in ("local", "online"):
        raise ApiError(400, "BAD_REQUEST", f"알 수 없는 모드: {mode}")
    if targetLang == "auto":
        raise ApiError(400, "BAD_REQUEST", "번역할 언어(targetLang)를 지정해야 합니다.")
    try:
        picked = parse_targets(kind, targets)
    except ValueError:
        raise ApiError(400, "BAD_REQUEST", "영상은 음성(audio)과 내부 텍스트(onscreen) 중에서 하나 이상 선택해야 합니다.")

    job = Job(
        kind=kind,
        file_name=file.filename or f"upload.{kind}",
        source_lang=sourceLang,
        target_lang=targetLang,
        mode=mode,
        targets=picked,
    )
    job.dir.mkdir(parents=True, exist_ok=True)
    suffix = re.sub(r"[^A-Za-z0-9.]", "", Path(job.file_name).suffix)[:10] or ".bin"
    job.input_path = job.dir / f"input{suffix}"

    limit, size = settings.max_upload_mb * 1024 * 1024, 0
    with job.input_path.open("wb") as f:
        while chunk := await file.read(1024 * 1024):
            size += len(chunk)
            if size > limit:
                f.close()
                job.input_path.unlink(missing_ok=True)
                raise ApiError(413, "FILE_TOO_LARGE", f"파일은 {_size_label(settings.max_upload_mb)} 이하여야 합니다.")
            f.write(chunk)

    jobs.submit(job)
    return ok(job.to_dict(jobs.queue_position(job)), status=202)


def _get(job_id: str) -> Job:
    job = jobs.jobs.get(job_id)
    if not job:
        raise ApiError(404, "BAD_REQUEST", "작업을 찾을 수 없습니다.")
    return job


@app.get("/jobs/{job_id}")
async def get_job(job_id: str):
    job = _get(job_id)
    return ok(job.to_dict(jobs.queue_position(job)))


@app.get("/jobs/{job_id}/files/{name}")
async def download(job_id: str, name: str):
    job = _get(job_id)
    meta = next((f for f in job.files if f["name"] == name), None)  # 등록된 결과 파일만 허용
    path = (job.dir / name).resolve()
    if not meta or not path.is_relative_to(job.dir.resolve()) or not path.is_file():
        raise ApiError(404, "BAD_REQUEST", "파일을 찾을 수 없습니다.")
    return FileResponse(path, media_type=meta["mime"], filename=name)
