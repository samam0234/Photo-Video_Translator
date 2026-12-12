"""사진 ZIP 풀기와 번역 기록 압축.

기록은 tar를 LZMA(단독 형식, 최고 단계)로 묶는다. ZIP보다 작고, 풀어 보면 원본 바이트다.
"""
import io
import json
import lzma
import re
import tarfile
import time
import zipfile
from pathlib import Path

from PIL import Image

from .media import MediaError

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".tif", ".tiff"}
MAX_IMAGES = 40


def is_zip_file(path: Path) -> bool:
    if path.suffix.lower() == ".zip":
        return True
    try:
        with path.open("rb") as f:
            return f.read(4).startswith(b"PK")
    except OSError:
        return False


def extract_images(zip_path: Path, dest: Path, max_bytes: int) -> list[Path]:
    """ZIP 안의 이미지만 꺼낸다. 경로 탈출과 과도한 압축 해제는 거절한다."""
    dest.mkdir(parents=True, exist_ok=True)
    saved: list[Path] = []
    total = 0
    try:
        with zipfile.ZipFile(zip_path) as archive:
            for info in archive.infolist():
                if info.is_dir() or info.flag_bits & 0x1:
                    continue
                name = Path(info.filename).name
                if not name or name.startswith(".") or name.startswith("__MACOSX"):
                    continue
                if Path(name).suffix.lower() not in IMAGE_EXT:
                    continue
                if info.file_size > max_bytes or total + info.file_size > max_bytes:
                    raise MediaError("압축을 푼 사진 용량이 업로드 한도를 넘습니다.")
                if len(saved) >= MAX_IMAGES:
                    raise MediaError(f"사진은 한 번에 {MAX_IMAGES}장까지 번역할 수 있습니다.")
                safe = re.sub(r"[^A-Za-z0-9._-]", "_", name)[:80]
                target = dest / f"{len(saved):02d}_{safe}"
                with archive.open(info) as src, target.open("wb") as out:
                    remaining = info.file_size
                    while remaining > 0:
                        chunk = src.read(min(1024 * 1024, remaining))
                        if not chunk:
                            break
                        out.write(chunk)
                        remaining -= len(chunk)
                total += info.file_size
                saved.append(target)
    except zipfile.BadZipFile as exc:
        raise MediaError("ZIP 파일을 열 수 없습니다.") from exc
    if not saved:
        raise MediaError("ZIP 안에 이미지 파일이 없습니다.")
    return saved


def _mime(name: str) -> str:
    ext = Path(name).suffix.lower()
    return {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
        ".gif": "image/gif",
        ".bmp": "image/bmp",
        ".txt": "text/plain",
        ".srt": "application/x-subrip",
        ".mp4": "video/mp4",
    }.get(ext, "application/octet-stream")


def _original_images(job) -> list[Path]:
    """번역으로 덮지 않은 원본 사진. 영상 원본은 용량이 커서 넣지 않는다."""
    unzipped = job.dir / "unzipped"
    if unzipped.is_dir():
        photos = sorted(path for path in unzipped.iterdir() if path.is_file() and path.suffix.lower() in IMAGE_EXT)
        if photos:
            return photos
    path = getattr(job, "input_path", None)
    if path and Path(path).is_file() and Path(path).suffix.lower() in IMAGE_EXT:
        return [Path(path)]
    return []


def _smaller_image(data: bytes, name: str) -> tuple[bytes, str, str]:
    """픽셀이 같은 무손실 WebP가 더 작으면 그걸로 저장한다. 화면은 같은 그림이다."""
    mime = _mime(name)
    if Path(name).suffix.lower() not in IMAGE_EXT:
        return data, name, mime
    try:
        image = Image.open(io.BytesIO(data))
        out = io.BytesIO()
        image.save(out, "WEBP", lossless=True, quality=100, method=6)
        webp = out.getvalue()
    except Exception:
        return data, name, mime
    if len(webp) >= len(data):
        return data, name, mime
    stem = str(Path(name).with_suffix(".webp"))
    return webp, stem.replace("\\", "/"), "image/webp"


def _tar_add(archive: tarfile.TarFile, name: str, data: bytes):
    info = tarfile.TarInfo(name)
    info.size = len(data)
    info.mtime = int(time.time())
    archive.addfile(info, io.BytesIO(data))


def build_archive(job) -> bytes:
    """원본 사진과 결과 파일을 LZMA로 묶는다. ZIP deflate보다 작다."""
    files: list[dict] = []
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.USTAR_FORMAT) as archive:
        for path in _original_images(job):
            data, name, mime = _smaller_image(path.read_bytes(), f"original/{path.name}")
            _tar_add(archive, name, data)
            files.append({"name": name, "label": "원본", "mime": mime, "role": "original"})
        for meta in job.files:
            path = job.dir / meta["name"]
            if not path.is_file():
                continue
            data, name, mime = _smaller_image(path.read_bytes(), meta["name"])
            _tar_add(archive, name, data)
            files.append({"name": name, "label": meta.get("label") or name, "mime": mime, "role": "result", "size": len(data)})
        record = {
            "id": job.id,
            "fileName": job.file_name,
            "kind": job.kind,
            "sourceLang": job.source_lang,
            "targetLang": job.target_lang,
            "createdAt": job.created_at,
            "originalText": (job.result or {}).get("originalText", ""),
            "translatedText": (job.result or {}).get("translatedText", ""),
            "segments": (job.result or {}).get("segments") or [],
            "files": files,
        }
        _tar_add(archive, "record.json", json.dumps(record, ensure_ascii=False).encode("utf-8"))
    return lzma.compress(raw.getvalue(), format=lzma.FORMAT_ALONE, preset=9)
