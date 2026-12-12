"""처리 파이프라인 — 이미지: 글자 인식 → 번역 → 번역 이미지 / 영상: 선택한 음성·내부 텍스트만 번역."""
import asyncio
import io
import re
import shutil
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path

from PIL import Image, ImageOps

from . import media
from .config import settings
from .jobs import Job
from .langs import font_for, lang_name
from . import engine
from .render import TextBox, refine_box, render_translated
from .translate import normalize_ocr_line, translate_texts

OCR_PROMPT = (
    "You are an OCR engine. Find every separate piece of text in the image (signs, labels, lines, captions).\n"
    "For each piece give the exact text as written (do not translate) and its bounding box.\n"
    'Return JSON only: {"lang": "<ISO 639-1 code of the main text>", '
    '"blocks": [{"text": "...", "box_2d": [y0, x0, y1, x1]}]}\n'
    "box_2d is normalized to 0-1000 with y first. Make exactly one block per text line "
    "(words on the same line belong to one block; different lines are different blocks).\n"
    'If there is no text return {"lang": "und", "blocks": []}.'
)


def _stem(job: Job) -> str:
    return Path(job.file_name).stem or "file"


def _result(job: Job, source_lang: str, original: str, translated: str, segments=None) -> dict:
    return {
        "id": job.id,
        "kind": job.kind,
        "fileName": job.file_name,
        "sourceLang": source_lang,
        "targetLang": job.target_lang,
        "originalText": original,
        "translatedText": translated,
        "segments": segments,
        "provider": {
            "recognizer": job.engines.get("recognizer", engine.LOCAL_TAG),
            "translator": job.engines.get("translator", engine.LOCAL_TAG),
        },
        "mock": False,
        "createdAt": job.created_at,
    }


def _write_txt(job: Job, original: str, translated: str):
    (job.dir / "translation.txt").write_text(
        f"[원문]\n{original}\n\n[번역 → {job.target_lang}]\n{translated}\n", encoding="utf-8"
    )
    job.add_file("translation.txt", "원문/번역 텍스트 (TXT)", "text/plain")


# ------------------------------------------------------------------ 이미지
def _image_inputs(job: Job) -> list[Path]:
    from .bundle import extract_images, is_zip_file

    path = job.input_path
    if path is None:
        raise media.MediaError("업로드한 파일이 없습니다.")
    if is_zip_file(path):
        return extract_images(path, job.dir / "unzipped", settings.max_upload_mb * 1024 * 1024)
    return [path]


async def _one_image(job: Job, path: Path, index: int, total: int) -> tuple[str, str, str]:
    label = f" ({index}/{total})" if total > 1 else ""
    job.set_stage("prepare", f"이미지 준비 중{label}", index, total)
    img = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    width, height = img.size
    send = img.copy()
    send.thumbnail((1536, 1536))
    buf = io.BytesIO()
    send.save(buf, "PNG")  # JPEG 로 보내면 좌표가 크게 틀리는 경우가 확인됨 → PNG 사용

    job.set_stage("ocr", f"글자 인식 중 ({engine.label(job)}){label}", index, total)
    data = await engine.chat_json(job, OCR_PROMPT, media=[buf.getvalue()], role="recognizer")
    blocks = []
    for block in data.get("blocks") or []:
        text, box = str(block.get("text", "")).strip(), block.get("box_2d")
        if not text or not (isinstance(box, list) and len(box) == 4):
            continue
        y0, x0, y1, x1 = (max(0, min(1000, float(v))) / 1000 for v in box)
        x0, y0, x1, y1 = int(x0 * width), int(y0 * height), int(x1 * width), int(y1 * height)
        if y1 - y0 < 2 or x1 - x0 < 2:
            continue
        blocks.append((text, refine_box(img, (x0, y0, x1, y1))))
    detected = job.source_lang if job.source_lang != "auto" else str(data.get("lang") or "und")

    job.set_stage("translate", f"번역 중{label}", index, total)
    translated = await translate_texts(job, [text for text, _ in blocks], job.source_lang, job.target_lang)

    job.set_stage("render", f"번역 이미지 만드는 중{label}", index, total)
    font_path, _ = font_for(job.target_lang)
    boxes = [TextBox(box, line) for (_, box), line in zip(blocks, translated)]
    rendered = await asyncio.to_thread(render_translated, img, boxes, font_path)
    stem = Path(path.name).stem or "image"
    prefix = f"{index:02d}_" if total > 1 else ""
    out_name = f"{prefix}{stem}_{job.target_lang}.png"
    rendered.save(job.dir / out_name)
    job.add_file(out_name, f"번역 이미지 {index}/{total} (PNG)" if total > 1 else "번역 이미지 (PNG)", "image/png")
    return "\n".join(text for text, _ in blocks), "\n".join(translated), detected


async def image_pipeline(job: Job):
    paths = await asyncio.to_thread(_image_inputs, job)
    originals: list[str] = []
    translateds: list[str] = []
    detected = job.source_lang
    total = len(paths)
    for index, path in enumerate(paths, 1):
        original, translated, lang = await _one_image(job, path, index, total)
        title = Path(path.name).stem
        originals.append(f"[{title}]\n{original}" if total > 1 else original)
        translateds.append(f"[{title}]\n{translated}" if total > 1 else translated)
        if detected in ("auto", "und", "") and lang not in ("", "und"):
            detected = lang
    original_text = "\n\n".join(originals)
    translated_text = "\n\n".join(translateds)
    _write_txt(job, original_text, translated_text)
    job.result = _result(job, detected if detected != "auto" else "und", original_text, translated_text)


def _norm_text(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).lower()
    text = re.sub(r"<br\s*/?>", "", text, flags=re.IGNORECASE)
    text = re.sub(r"[\s、。,.!?！？…・:：;；\"'「」『』()（）\[\]【】\-—~～♡♪]", "", text)
    return text


def _line_similar(a: str, b: str) -> bool:
    na, nb = _norm_text(a), _norm_text(b)
    if not na or not nb:
        return False
    if na == nb:
        return True
    short, long = (na, nb) if len(na) <= len(nb) else (nb, na)
    if len(short) >= 4 and short in long and len(short) / len(long) >= 0.55:
        return True
    return SequenceMatcher(None, na, nb).ratio() >= 0.72


def same_scene_text(a: str, b: str) -> bool:
    """같은 장면의 자막인지. 한 줄만 다시 읽혀도, 철자가 조금만 달라도 한 번만 번역한다."""
    if _line_similar(a, b):
        return True
    la = [line for line in a.splitlines() if _norm_text(line)]
    lb = [line for line in b.splitlines() if _norm_text(line)]
    if not la or not lb:
        return False
    return all(any(_line_similar(x, y) for y in lb) for x in la) or all(any(_line_similar(y, x) for x in la) for y in lb)


def _prefer_text(old: str, new: str) -> str:
    return new if len(_norm_text(new)) > len(_norm_text(old)) else old


def clean_ocr_text(text: str) -> str:
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.IGNORECASE)
    lines = []
    for line in text.splitlines():
        line = normalize_ocr_line(line)
        if not line or _ocr_fragment(line):
            continue
        if lines and same_scene_text(lines[-1], line):
            lines[-1] = _prefer_text(lines[-1], line)
        else:
            lines.append(line)
    return "\n".join(lines)


def _ocr_fragment(line: str) -> bool:
    """한 글자 가나처럼 문장이 되지 않는 조각은 번역하지 않는다."""
    compact = re.sub(r"\s+", "", line)
    return bool(re.fullmatch(r"[\u3040-\u30ff]", compact))


def group_frame_texts(
    samples: list[tuple[float, str]],
    interval: float,
    duration: float | None,
    window: float = 8.0,
) -> list[tuple[float, float, str]]:
    """비슷한 글자는 한 장면으로 합친다. 직전 줄이 아니어도 몇 초 안이면 다시 번역하지 않는다."""
    groups: list[list] = []
    for t, raw in samples:
        text = clean_ocr_text(raw)
        end = t + interval
        if duration is not None:
            end = min(end, duration)
        if text and groups and same_scene_text(groups[-1][2], text):
            groups[-1][1] = end
            groups[-1][2] = _prefer_text(groups[-1][2], text)
        elif text:
            if groups and groups[-1][1] > t:
                groups[-1][1] = t
            groups.append([t, end, text])
        elif groups:
            groups[-1][1] = t
    if duration is not None:
        for group in groups:
            group[1] = min(group[1], duration)
    merged: list[list] = []
    for start, end, text in groups:
        folded = False
        for i in range(len(merged) - 1, -1, -1):
            prev_start, prev_end, prev_text = merged[i]
            if start - prev_end > window and start - prev_start > window:
                break
            if same_scene_text(prev_text, text):
                merged[i] = [prev_start, max(prev_end, end), _prefer_text(prev_text, text)]
                folded = True
                break
        if not folded:
            merged.append([start, end if end > start else start + 0.2, text])
    return [(start, end, text) for start, end, text in merged]


def _png_bytes(path: Path) -> bytes:
    img = Image.open(path).convert("RGB")
    img.thumbnail((1536, 1536))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def _block_text(data: dict) -> tuple[str, str]:
    lines = [str(b.get("text", "")).strip() for b in data.get("blocks") or []]
    text = "\n".join(line for line in lines if line)
    return text, str(data.get("lang") or "und")


# ------------------------------------------------------------------ 영상 / 음성
def _stt_prompt(source: str) -> str:
    hint = "" if source == "auto" else f" The speech is in {lang_name(source)}."
    return (
        "Transcribe the speech in this audio exactly as spoken, in the original language (do not translate)."
        f"{hint}\n"
        'Return JSON only: {"lang": "<ISO 639-1 code>", "text": "..."}. '
        'If there is no speech return {"lang": "und", "text": ""}.'
    )


async def _audio_segments(job: Job) -> tuple[list[tuple[float, float, str]], list[str]]:
    job.set_stage("extract", "음성 추출 중 (ffmpeg)")
    wav = job.dir / "audio.wav"
    await asyncio.to_thread(media.extract_audio, job.input_path, wav)
    chunks = await asyncio.to_thread(media.speech_chunks, wav)
    segs: list[tuple[float, float, str]] = []
    langs: list[str] = []
    for i, (start, end) in enumerate(chunks, 1):
        job.set_stage("stt", f"음성 인식 중 ({engine.label(job)})", i, len(chunks))
        piece = job.dir / "chunk.wav"
        await asyncio.to_thread(media.slice_wav, wav, piece, start, end)
        data = await engine.chat_json(job, _stt_prompt(job.source_lang), media=[piece.read_bytes()], role="recognizer")
        text = str(data.get("text") or "").strip()
        if text:
            segs.append((start, end, text))
            langs.append(str(data.get("lang") or "und"))
    (job.dir / "chunk.wav").unlink(missing_ok=True)
    wav.unlink(missing_ok=True)
    return segs, langs


async def _onscreen_segments(job: Job, duration: float | None) -> tuple[list[tuple[float, float, str]], list[str]]:
    frames_dir = job.dir / "frames"
    try:
        job.set_stage("extract", "화면 프레임 추출 중 (ffmpeg)")
        frames = await asyncio.to_thread(media.extract_frames, job.input_path, frames_dir, settings.frame_interval_sec)
        samples: list[tuple[float, str]] = []
        langs: list[str] = []
        for i, (t, path) in enumerate(frames, 1):
            job.set_stage("ocr", f"화면 글자 인식 중 ({engine.label(job)})", i, len(frames))
            data = await engine.chat_json(job, OCR_PROMPT, media=[_png_bytes(path)], role="recognizer")
            text, lang = _block_text(data)
            samples.append((t, text))
            if text:
                langs.append(lang)
        grouped = group_frame_texts(samples, settings.frame_interval_sec, duration)
        return grouped, langs
    finally:
        shutil.rmtree(frames_dir, ignore_errors=True)


def _as_segments(rows: list[tuple[float, float, str]], translated: list[str], track: str) -> list[dict]:
    return [
        {"start": round(s, 2), "end": round(e, 2), "original": original, "translated": text, "track": track}
        for (s, e, original), text in zip(rows, translated)
    ]


def _write_track_srt(job: Job, stem: str, segments: list[dict], track: str):
    if not segments:
        return None
    label = "음성" if track == "audio" else "내부 텍스트"
    suffix = "" if track == "audio" else "_onscreen"
    job.set_stage("subtitle", f"{label} 자막 파일 만드는 중")
    srt_tr = f"{stem}{suffix}_{job.target_lang}.srt"
    media.write_srt(job.dir / srt_tr, [(x["start"], x["end"], x["translated"]) for x in segments])
    job.add_file(srt_tr, f"{label} 번역 자막 (SRT, {job.target_lang})", "application/x-subrip")
    srt_or = f"{stem}{suffix}_original.srt"
    media.write_srt(job.dir / srt_or, [(x["start"], x["end"], x["original"]) for x in segments])
    job.add_file(srt_or, f"{label} 원문 자막 (SRT)", "application/x-subrip")
    return srt_tr


async def video_pipeline(job: Job):
    targets = set(job.targets or ["audio"])
    job.set_stage("prepare", "파일 분석 중")
    info = await asyncio.to_thread(media.probe, job.input_path)
    if "audio" in targets and not info["has_audio"]:
        raise media.MediaError("음성 번역을 선택했지만 파일에 음성 트랙이 없습니다.")
    if "onscreen" in targets and not info["has_video"]:
        raise media.MediaError("내부 텍스트 번역을 선택했지만 영상 화면이 없습니다.")

    audio_rows: list[tuple[float, float, str]] = []
    screen_rows: list[tuple[float, float, str]] = []
    langs: list[str] = []
    if "audio" in targets:
        audio_rows, audio_langs = await _audio_segments(job)
        langs += audio_langs
    if "onscreen" in targets:
        screen_rows, screen_langs = await _onscreen_segments(job, info.get("duration"))
        langs += screen_langs

    detected = job.source_lang if job.source_lang != "auto" else (max(set(langs), key=langs.count) if langs else "und")
    job.set_stage("translate", "번역 중")
    audio_tr = await translate_texts(job, [t for _, _, t in audio_rows], job.source_lang, job.target_lang) if "audio" in targets else []
    screen_tr = await translate_texts(job, [t for _, _, t in screen_rows], job.source_lang, job.target_lang) if "onscreen" in targets else []
    audio_segments = _as_segments(audio_rows, audio_tr, "audio")
    screen_segments = _as_segments(screen_rows, screen_tr, "onscreen")

    stem = _stem(job)
    audio_srt = _write_track_srt(job, stem, audio_segments, "audio") if audio_segments else None
    screen_srt = _write_track_srt(job, stem, screen_segments, "onscreen") if screen_segments else None

    if info["has_video"] and (audio_srt or screen_srt):
        job.set_stage("render", "자막 입힌 영상 만드는 중 (ffmpeg)")
        font_path, family = font_for(job.target_lang)
        out_name = f"{stem}_{job.target_lang}.mp4"
        if audio_srt and screen_srt:
            await asyncio.to_thread(
                media.burn_subtitles, job.dir, job.input_path.name, audio_srt, out_name, font_path, family, 2, [(screen_srt, 8)]
            )
        elif audio_srt:
            await asyncio.to_thread(
                media.burn_subtitles, job.dir, job.input_path.name, audio_srt, out_name, font_path, family, 2
            )
        else:
            await asyncio.to_thread(
                media.burn_subtitles, job.dir, job.input_path.name, screen_srt, out_name, font_path, family, 8
            )
        job.add_file(out_name, "번역 영상 (MP4, 자막 입힘)", "video/mp4")

    parts_original, parts_translated = [], []
    if "audio" in targets:
        parts_original.append("[음성]\n" + "\n".join(x["original"] for x in audio_segments))
        parts_translated.append("[음성]\n" + "\n".join(x["translated"] for x in audio_segments))
    if "onscreen" in targets:
        parts_original.append("[내부 텍스트]\n" + "\n".join(x["original"] for x in screen_segments))
        parts_translated.append("[내부 텍스트]\n" + "\n".join(x["translated"] for x in screen_segments))
    original_text = "\n\n".join(parts_original)
    translated_text = "\n\n".join(parts_translated)
    _write_txt(job, original_text, translated_text)
    job.result = _result(job, detected, original_text, translated_text, audio_segments + screen_segments)
