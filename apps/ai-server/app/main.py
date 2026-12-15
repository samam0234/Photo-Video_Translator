"""FastAPI AI 서버 진입점.

실행 (루트에서): npm run ai   →  http://127.0.0.1:8000  (API 문서: /docs)

모든 응답은 Next.js 와 같은 봉투 형식: {"ok": true, "data": ...} / {"ok": false, "error": {"code", "message"}}
"""
import asyncio
import json
import logging
import re
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import Body, FastAPI, File, Form, Header, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response

from .bundle import build_archive
from .config import settings
from .jobs import Job, jobs, parse_infer_speed, parse_targets
from .cloud_client import cloud
from .ollama_client import ollama
from .pipelines import image_pipeline, video_pipeline
from . import lexicon
from .crawler import clean_url, host_allowed, normalize_domain
from .learning import MAX_PAGES, learn_pipeline
from .langs import LANG_NAMES

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

jobs.register("image", image_pipeline)
jobs.register("video", video_pipeline)
jobs.register("learn", learn_pipeline)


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


@app.exception_handler(RequestValidationError)
async def _validation_error(_req: Request, exc: RequestValidationError):
    return JSONResponse({"ok": False, "error": {"code": "BAD_REQUEST", "message": "요청 형식이 올바르지 않습니다."}}, status_code=400)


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
ZIP_MIME = {"application/zip", "application/x-zip-compressed", "multipart/x-zip"}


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
    inferSpeed: str = Form("1"),
    mode: str = Header("local", alias="x-app-mode"),
):
    if kind not in ACCEPT:
        raise ApiError(404, "BAD_REQUEST", f"알 수 없는 종류: {kind}")
    mime = file.content_type or ""
    filename = file.filename or ""
    zip_upload = kind == "image" and (mime in ZIP_MIME or filename.lower().endswith(".zip"))
    if not zip_upload and not ACCEPT[kind](mime):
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
        infer_speed=parse_infer_speed(inferSpeed),
    )
    job.dir.mkdir(parents=True, exist_ok=True)
    suffix = ".zip" if zip_upload else (re.sub(r"[^A-Za-z0-9.]", "", Path(job.file_name).suffix)[:10] or ".bin")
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


@app.get("/jobs/{job_id}/archive")
async def archive(job_id: str):
    """완료된 작업의 원본 사진과 결과를 LZMA로 내려준다. ZIP보다 작고, 풀어 보면 원본 픽셀이다."""
    job = _get(job_id)
    if job.status != "done":
        raise ApiError(409, "BAD_REQUEST", "완료된 번역만 저장할 수 있습니다.")
    data = await asyncio.to_thread(build_archive, job)
    return Response(
        data,
        media_type="application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{job.id}.pvx"'},
    )


# ------------------------------------------------------------------ 웹 언어 학습 (운영자용)
# 허용 사이트에서만 언어 표현을 배워 용어집에 쌓는다. 사용자 업로드 데이터는 쓰지 않는다.
@app.get("/learn/sources")
async def learn_sources():
    return ok(lexicon.list_sources())


@app.post("/learn/sources", status_code=201)
async def learn_add_source(body: dict = Body(...)):
    try:
        domain = normalize_domain(str(body.get("domain") or ""))
    except ValueError as exc:
        raise ApiError(400, "BAD_REQUEST", str(exc))
    return ok(lexicon.add_source(domain, str(body.get("note") or "")), status=201)


@app.delete("/learn/sources/{source_id}")
async def learn_remove_source(source_id: int):
    if not lexicon.remove_source(source_id):
        raise ApiError(404, "BAD_REQUEST", "사이트를 찾을 수 없습니다.")
    return ok({"removed": source_id})


@app.post("/learn", status_code=202)
async def learn_start(body: dict = Body(...)):
    domain = str(body.get("domain") or "")
    if domain not in lexicon.allowed_domains():
        raise ApiError(400, "BAD_REQUEST", "허용 목록에 등록된 사이트만 학습할 수 있습니다.")
    source, target = str(body.get("sourceLang") or ""), str(body.get("targetLang") or "")
    if source not in LANG_NAMES or source == "auto" or target not in LANG_NAMES or target == "auto":
        raise ApiError(400, "BAD_REQUEST", "배울 언어(sourceLang)와 번역 언어(targetLang)를 지정해야 합니다.")
    if source == target:
        raise ApiError(400, "BAD_REQUEST", "배울 언어와 번역 언어가 같습니다.")
    seeds_raw = body.get("seeds") or []
    if not isinstance(seeds_raw, list) or len(seeds_raw) > 20:
        raise ApiError(400, "BAD_REQUEST", "시작 주소는 20개 이하의 목록이어야 합니다.")
    seeds = []
    for raw in seeds_raw:
        url = clean_url(str(raw))
        if not url.startswith(("http://", "https://")) or not host_allowed(urlsplit(url).hostname, [domain]):
            raise ApiError(400, "BAD_REQUEST", f"시작 주소가 {domain} 에 속하지 않습니다: {raw}")
        seeds.append(url)
    try:
        max_pages = max(1, min(int(body.get("maxPages") or 5), MAX_PAGES))
    except (TypeError, ValueError):
        raise ApiError(400, "BAD_REQUEST", "maxPages 는 숫자여야 합니다.")

    job = Job(kind="learn", file_name=f"웹 학습: {domain}", source_lang=source, target_lang=target, mode="local")
    job.dir.mkdir(parents=True, exist_ok=True)
    job.input_path = job.dir / "input.json"
    job.input_path.write_text(
        json.dumps({"domain": domain, "seeds": seeds, "sourceLang": source, "targetLang": target, "maxPages": max_pages}, ensure_ascii=False),
        encoding="utf-8",
    )
    jobs.submit(job)
    return ok(job.to_dict(jobs.queue_position(job)), status=202)


@app.get("/learn/entries")
async def learn_entries(sourceLang: str | None = None, targetLang: str | None = None, q: str | None = None, limit: int = 200):
    return ok({**lexicon.list_entries(sourceLang, targetLang, (q or "").strip()[:80] or None, limit), "stats": lexicon.stats()})


@app.delete("/learn/entries/{entry_id}")
async def learn_remove_entry(entry_id: int):
    if not lexicon.remove_entry(entry_id):
        raise ApiError(404, "BAD_REQUEST", "표현을 찾을 수 없습니다.")
    return ok({"removed": entry_id})
