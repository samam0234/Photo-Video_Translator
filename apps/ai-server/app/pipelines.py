"""처리 파이프라인 — 이미지: 글자 인식 → 번역 → 번역 이미지 / 영상: 음성 인식 → 번역 → 자막·자막 입힌 영상."""
import asyncio
import io
from pathlib import Path

from PIL import Image, ImageOps

from . import media
from .config import settings
from .jobs import Job
from .langs import font_for, lang_name
from .ollama_client import ollama
from .render import TextBox, refine_box, render_translated
from .translate import translate_texts

MODEL_TAG = f"ollama:{settings.local_model}"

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
        "provider": {"recognizer": MODEL_TAG, "translator": MODEL_TAG},
        "mock": False,
        "createdAt": job.created_at,
    }


def _write_txt(job: Job, original: str, translated: str):
    (job.dir / "translation.txt").write_text(
        f"[원문]\n{original}\n\n[번역 → {job.target_lang}]\n{translated}\n", encoding="utf-8"
    )
    job.add_file("translation.txt", "원문/번역 텍스트 (TXT)", "text/plain")


# ------------------------------------------------------------------ 이미지
async def image_pipeline(job: Job):
    job.set_stage("prepare", "이미지 준비 중")
    img = ImageOps.exif_transpose(Image.open(job.input_path)).convert("RGB")
    W, H = img.size
    send = img.copy()
    send.thumbnail((1536, 1536))
    buf = io.BytesIO()
    send.save(buf, "PNG")  # JPEG 로 보내면 좌표가 크게 틀리는 경우가 확인됨 → PNG 사용

    job.set_stage("ocr", f"글자 인식 중 ({settings.local_model})")
    data = await ollama.chat_json(OCR_PROMPT, media=[buf.getvalue()], on_token=job.add_token, on_notice=job.set_notice)
    blocks = []
    for b in data.get("blocks") or []:
        text, box = str(b.get("text", "")).strip(), b.get("box_2d")
        if not text or not (isinstance(box, list) and len(box) == 4):
            continue
        y0, x0, y1, x1 = (max(0, min(1000, float(v))) / 1000 for v in box)
        x0, y0, x1, y1 = int(x0 * W), int(y0 * H), int(x1 * W), int(y1 * H)
        if y1 - y0 < 2 or x1 - x0 < 2:
            continue
        blocks.append((text, refine_box(img, (x0, y0, x1, y1))))
    detected = job.source_lang if job.source_lang != "auto" else str(data.get("lang") or "und")

    job.set_stage("translate", "번역 중")
    translated = await translate_texts(job, [t for t, _ in blocks], job.source_lang, job.target_lang)

    job.set_stage("render", "번역 이미지 만드는 중")
    font_path, _ = font_for(job.target_lang)
    boxes = [TextBox(box, tr) for (_, box), tr in zip(blocks, translated)]
    out = await asyncio.to_thread(render_translated, img, boxes, font_path)
    out_name = f"{_stem(job)}_{job.target_lang}.png"
    out.save(job.dir / out_name)
    job.add_file(out_name, "번역 이미지 (PNG)", "image/png")

    original_text = "\n".join(t for t, _ in blocks)
    translated_text = "\n".join(translated)
    _write_txt(job, original_text, translated_text)
    job.result = _result(job, detected, original_text, translated_text)


# ------------------------------------------------------------------ 영상 / 음성
def _stt_prompt(source: str) -> str:
    hint = "" if source == "auto" else f" The speech is in {lang_name(source)}."
    return (
        "Transcribe the speech in this audio exactly as spoken, in the original language (do not translate)."
        f"{hint}\n"
        'Return JSON only: {"lang": "<ISO 639-1 code>", "text": "..."}. '
        'If there is no speech return {"lang": "und", "text": ""}.'
    )


async def video_pipeline(job: Job):
    job.set_stage("prepare", "파일 분석 중")
    info = await asyncio.to_thread(media.probe, job.input_path)
    if not info["has_audio"]:
        raise media.MediaError("파일에 음성 트랙이 없습니다.")

    job.set_stage("extract", "음성 추출 중 (ffmpeg)")
    wav = job.dir / "audio.wav"
    await asyncio.to_thread(media.extract_audio, job.input_path, wav)
    chunks = await asyncio.to_thread(media.speech_chunks, wav)

    segs: list[tuple[float, float, str]] = []
    langs: list[str] = []
    for i, (s, e) in enumerate(chunks, 1):
        job.set_stage("stt", f"음성 인식 중 ({settings.local_model})", i, len(chunks))
        piece = job.dir / "chunk.wav"
        await asyncio.to_thread(media.slice_wav, wav, piece, s, e)
        data = await ollama.chat_json(_stt_prompt(job.source_lang), media=[piece.read_bytes()], on_token=job.add_token, on_notice=job.set_notice)
        text = str(data.get("text") or "").strip()
        if text:
            segs.append((s, e, text))
            langs.append(str(data.get("lang") or "und"))
    (job.dir / "chunk.wav").unlink(missing_ok=True)
    wav.unlink(missing_ok=True)

    detected = job.source_lang if job.source_lang != "auto" else (max(set(langs), key=langs.count) if langs else "und")

    job.set_stage("translate", "번역 중")
    translated = await translate_texts(job, [t for _, _, t in segs], job.source_lang, job.target_lang)
    segments = [
        {"start": round(s, 2), "end": round(e, 2), "original": o, "translated": t}
        for (s, e, o), t in zip(segs, translated)
    ]

    stem = _stem(job)
    if segments:
        job.set_stage("subtitle", "자막 파일 만드는 중")
        srt_tr = f"{stem}_{job.target_lang}.srt"
        media.write_srt(job.dir / srt_tr, [(x["start"], x["end"], x["translated"]) for x in segments])
        job.add_file(srt_tr, f"번역 자막 (SRT, {job.target_lang})", "application/x-subrip")
        srt_or = f"{stem}_original.srt"
        media.write_srt(job.dir / srt_or, [(x["start"], x["end"], x["original"]) for x in segments])
        job.add_file(srt_or, "원문 자막 (SRT)", "application/x-subrip")

        if info["has_video"]:
            job.set_stage("render", "자막 입힌 영상 만드는 중 (ffmpeg)")
            font_path, family = font_for(job.target_lang)
            out_name = f"{stem}_{job.target_lang}.mp4"
            await asyncio.to_thread(
                media.burn_subtitles, job.dir, job.input_path.name, srt_tr, out_name, font_path, family
            )
            job.add_file(out_name, "번역 영상 (MP4, 자막 입힘)", "video/mp4")

    original_text = "\n".join(x["original"] for x in segments)
    translated_text = "\n".join(x["translated"] for x in segments)
    _write_txt(job, original_text, translated_text)
    job.result = _result(job, detected, original_text, translated_text, segments)
