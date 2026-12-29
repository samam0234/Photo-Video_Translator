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
from . import column_view, engine, ocr_consensus
from .render import TextBox, caption_bands, fit_text_box, render_translated
from .translate import normalize_ocr_line, translate_texts
from .writing_flow import flow_hint, order_blocks

OCR_PROMPT = (
    "You are an OCR engine. Read every visible text string in the image.\n"
    "Do not skip small print, corner text, captions, labels, numbers, watermarks, or a second line.\n"
    "Do not summarize, do not translate, and do not leave a line out because it looks unimportant.\n"
    "Decide the writing flow.\n"
    "- horizontal: each line goes left to right, then the next line is below. "
    "This is Western order and modern Korean or Japanese horizontal text.\n"
    "- vertical: East Asian vertical writing (Korean 세로쓰기, Japanese 縦書き tategaki). "
    "Read a column from top to bottom. The next column is to the LEFT. "
    "The first column is the top-right one, not the top-left.\n"
    "One block is one horizontal line, or one vertical column with its characters already in top-to-bottom order.\n"
    "Never join two neighboring columns or two neighboring lines into one block.\n"
    "The box must cover the whole line or the whole column, including letters at the left or right edge of the image.\n"
    "Copy every character exactly as printed. Write a kana once if it appears once. Do not add a repeated kana.\n"
    "Keep dakuten, handakuten, and small kana as written. Do not replace a character with a similar-looking one.\n"
    "For each block give the exact text as written and its bounding box.\n"
    'Return JSON only: {"lang": "<ISO 639-1 code of the main text>", "flow": "horizontal" or "vertical", '
    '"blocks": [{"text": "...", "box_2d": [y0, x0, y1, x1]}]}\n'
    "box_2d is normalized to 0-1000 with y first.\n"
    'If there is no text return {"lang": "und", "flow": "horizontal", "blocks": []}.'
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


def ocr_views(size: tuple[int, int]) -> list[tuple[int, int, int, int]]:
    """전체와, 큰 그림이면 겹치는 위·아래 또는 왼쪽·오른쪽. (x, y, w, h) 픽셀."""
    w, h = size
    views = [(0, 0, w, h)]
    if max(w, h) < 1000 or w < 2 or h < 2:
        return views
    if h >= w:
        span = max(1, int(h * 0.62))
        views.append((0, 0, w, span))
        views.append((0, h - span, w, span))
    else:
        span = max(1, int(w * 0.62))
        views.append((0, 0, span, h))
        views.append((w - span, 0, span, h))
    return views


def map_box(box_2d, origin: tuple[int, int, int, int]) -> tuple[int, int, int, int] | None:
    """모델의 0-1000 좌표를 전체 이미지 픽셀로 옮긴다. 글자 크기가 아니면 None."""
    if not (isinstance(box_2d, list) and len(box_2d) == 4):
        return None
    ox, oy, tw, th = origin
    try:
        y0, x0, y1, x1 = (max(0.0, min(1000.0, float(v))) / 1000 for v in box_2d)
    except (TypeError, ValueError):
        return None
    px0, py0 = ox + int(x0 * tw), oy + int(y0 * th)
    px1, py1 = ox + int(x1 * tw), oy + int(y1 * th)
    if px1 - px0 < 2 or py1 - py0 < 2:
        return None
    return (px0, py0, px1, py1)


def box_iou(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> float:
    """두 글자 상자가 같은 자리인지. 0이면 안 겹치고 1이면 완전히 같다."""
    ax0, ay0, ax1, ay1 = a
    bx0, by0, bx1, by1 = b
    ix0, iy0 = max(ax0, bx0), max(ay0, by0)
    ix1, iy1 = min(ax1, bx1), min(ay1, by1)
    inter = max(0, ix1 - ix0) * max(0, iy1 - iy0)
    if inter == 0:
        return 0.0
    area_a = max(1, (ax1 - ax0) * (ay1 - ay0))
    area_b = max(1, (bx1 - bx0) * (by1 - by0))
    return inter / (area_a + area_b - inter)


def text_already_kept(text: str, kept: list[str]) -> bool:
    """같은 줄만 걸러 낸다. 글자만 조금 다른 다른 문장은 남긴다."""
    n = _norm_text(text)
    if not n:
        return True
    for old in kept:
        o = _norm_text(old)
        if not o:
            continue
        if n == o:
            return True
        if min(len(n), len(o)) >= 8 and SequenceMatcher(None, n, o).ratio() >= 0.92:
            return True
    return False


def _missing_prompt(found: list[str]) -> str:
    listed = "\n".join(f"- {line}" for line in found[:80]) or "(none)"
    return (
        "These lines were already read from the image:\n"
        f"{listed}\n"
        "Look again. Return only visible text that is not in the list above.\n"
        "Do not repeat a listed line and do not translate. "
        "Keep the same flow: horizontal is left-to-right then downward; "
        "vertical (Korean 세로쓰기, Japanese tategaki) is top-to-bottom, next column to the left.\n"
        "One block is one line or one column. Do not mix two columns. "
        "Copy characters exactly and do not repeat a kana that is written once. "
        "Keep small kana small. Do not replace a kanji with a similar-looking one. "
        "Japanese text uses Japanese characters only.\n"
        'If nothing is missing return {"lang": "und", "flow": "horizontal", "blocks": []}.\n'
        'JSON only: {"lang": "<ISO 639-1>", "flow": "horizontal" or "vertical", '
        '"blocks": [{"text": "...", "box_2d": [y0, x0, y1, x1]}]}\n'
        "box_2d is 0-1000 with y first. One block per missing line or vertical column."
    )


def _png_of(img: Image.Image, max_side: int = 1536) -> bytes:
    send = img.copy()
    send.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    send.save(buf, "PNG")  # JPEG 로 보내면 좌표가 크게 틀리는 경우가 확인됨 → PNG 사용
    return buf.getvalue()


def _blocks_from(data: dict, origin: tuple[int, int, int, int]) -> list[tuple[str, tuple[int, int, int, int] | None]]:
    parsed: list[tuple[str, tuple[int, int, int, int] | None]] = []
    for block in data.get("blocks") or []:
        text = _clean_crop_text(str(block.get("text", "")))
        if not text:
            continue
        parsed.append((text, map_box(block.get("box_2d"), origin)))
    return parsed


def _place_box(img: Image.Image, box: tuple[int, int, int, int] | None):
    """말풍선 바탕이 있으면 글자 칸 전체로 상자를 맞춘다. 없으면 가로줄 보정을 쓴다."""
    if box is None:
        return None
    return fit_text_box(img, box)


def _absorb(img: Image.Image, kept: list[tuple[str, tuple | None]], incoming: list[tuple[str, tuple | None]]):
    """같은 글자나 같은 자리의 상자는 한 줄로 둔다. 다른 자리의 같은 문구는 각각 남긴다."""
    for text, box in incoming:
        merged = False
        for i, (old, old_box) in enumerate(kept):
            same_words = text_already_kept(text, [old])
            same_place = box is not None and old_box is not None and box_iou(box, old_box) >= 0.5
            if same_place:
                if same_words:
                    kept[i] = (_prefer_text(old, text), old_box)
                merged = True
                break
            if same_words and box is None:
                merged = True
                break
            if same_words and old_box is None and box is not None:
                kept[i] = (_prefer_text(old, text), _place_box(img, box))
                merged = True
                break
        if not merged:
            kept.append((text, _place_box(img, box)))


async def _scan(job: Job, img: Image.Image, origin: tuple[int, int, int, int], prompt: str) -> dict:
    ox, oy, tw, th = origin
    tile = img.crop((ox, oy, ox + tw, oy + th))
    return await engine.chat_json(job, prompt, media=[_png_of(tile)], role="recognizer")


COLUMN_PROMPT = (
    "Read only the text in this crop.\n"
    "If the letters form a vertical column, read them from top to bottom as one string.\n"
    "If they form a horizontal line, read left to right.\n"
    "Copy every character exactly as printed. Write a kana once if it appears once. "
    "Do not add a repeated kana. Do not insert spaces between Japanese or Korean characters. "
    "Keep small kana small: ゃゅょぁぃぅぇぉっ must stay small when the print is small. "
    "Distinguish similar kanji by their strokes. Do not replace a kanji with a look-alike. "
    "Japanese text uses Japanese characters only. Do not mix in Cyrillic or Latin look-alikes. "
    "Do not translate. Do not mix in letters from outside this crop.\n"
    'Return JSON only: {"text": "..."}. If there is no text return {"text": ""}.'
)

CONFIRM_PROMPT = (
    "Read this crop again and copy the printed characters exactly.\n"
    "Keep small kana small. Check each kanji stroke. "
    "Do not replace a character with a similar-looking one. "
    "Japanese text uses Japanese characters only.\n"
    'Return JSON only: {"text": "..."}. If there is no text return {"text": ""}.'
)

_CROP_PAD = 8
_CROP_TOP_EXTRA = 16


def _crop_image(img: Image.Image, box: tuple[int, int, int, int]) -> Image.Image:
    """칸 다시 읽기용 그림. 세로 칸은 앞글자가 잘리지 않게 위쪽 여백만 더 둔다."""
    W, H = img.size
    x0, y0, x1, y1 = box
    vertical = (y1 - y0) > (x1 - x0) * 1.25
    top = _CROP_PAD + (_CROP_TOP_EXTRA if vertical else 0)
    crop = img.crop((max(0, x0 - _CROP_PAD), max(0, y0 - top), min(W, x1 + _CROP_PAD), min(H, y1 + _CROP_PAD)))
    short = min(crop.size)
    if short < 160:
        scale = max(2, (160 + short - 1) // short)
        crop = crop.resize((crop.width * scale, crop.height * scale), Image.Resampling.BICUBIC)
    return crop


def _choice_prompt(candidates: list[str]) -> str:
    listed = "\n".join(f"- {text}" for text in candidates[:8])
    return (
        "Read this crop again and copy the printed characters exactly.\n"
        "These readings were produced for this same crop:\n"
        f"{listed}\n"
        "Look at each stroke and keep the reading that matches the print. "
        "Keep small kana small. Do not invent letters that are not printed. "
        "Do not mix in letters from outside this crop. "
        "Japanese text uses Japanese characters only.\n"
        'Return JSON only: {"text": "..."}. If there is no text return {"text": ""}.'
    )


def _odd_ocr(text: str) -> bool:
    """일본어·한국어 글줄에 다른 문자 체계가 섞이면 다시 읽는다."""
    for ch in text:
        if ch.isspace() or ch in "…・ーｰ、。！？!?.,:：;~～":
            continue
        code = ord(ch)
        kana = 0x3040 <= code <= 0x30FF
        cjk = 0x4E00 <= code <= 0x9FFF
        hangul = 0xAC00 <= code <= 0xD7A3
        digit = ch.isdigit()
        if not (kana or cjk or hangul or digit):
            return True
    return False


async def _read_crop(job: Job, img: Image.Image, box: tuple[int, int, int, int]) -> str:
    crop = _crop_image(img, box)
    data = await engine.chat_json(job, COLUMN_PROMPT, media=[_png_of(crop, 2048)], role="recognizer")
    text = _clean_crop_text(str(data.get("text") or ""))
    if _odd_ocr(text):
        again = await engine.chat_json(job, CONFIRM_PROMPT, media=[_png_of(crop, 2048)], role="recognizer")
        retry = _clean_crop_text(str(again.get("text") or ""))
        if retry and not _odd_ocr(retry):
            text = retry
    return text


def _clean_crop_text(text: str) -> str:
    text = normalize_ocr_line(text)
    if text and all(ord(ch) > 127 or ch.isspace() for ch in text):
        text = text.replace(" ", "")
    return text


ROW_PROMPT = (
    "This image shows one line of printed text. Transcribe it exactly, character by character, "
    "from left to right. Keep small kana small. Check each kanji stroke. Do not translate.\n"
    'Return JSON only: {"text": "..."}. If there is no text return {"text": ""}.'
)

# 같은 칸을 서로 다른 크기·간격·지시로 읽어 독립된 후보를 모은다. (글자 크기, 간격, 줄당 글자 수, 지시)
_ROW_VIEWS = (
    (64, 1.15, 0, COLUMN_PROMPT),
    (72, 1.1, 0, CONFIRM_PROMPT),
    (48, 1.25, 0, CONFIRM_PROMPT),
    (80, 1.2, 0, ROW_PROMPT),
    (56, 1.3, 8, COLUMN_PROMPT),
)
_GROUP_VIEWS = ((72, 1.25), (56, 1.2))


def _group_prompt(n: int) -> str:
    return (
        f"This image has exactly {n} separate lines of printed text. "
        "Transcribe each line exactly, from the top line to the bottom line. Never join two lines. "
        "Keep small kana small. Do not translate.\n"
        f'Return JSON only: {{"lines": ["..."]}} with exactly {n} strings.'
    )


def _usable(text: str, column: column_view.Column) -> str:
    """그림의 글자 수와 크게 다르거나 다른 문자 체계가 섞인 후보는 버린다."""
    text = ocr_consensus.tidy(text)
    n = len(ocr_consensus.body(text))
    if n < 2 or _odd_ocr(ocr_consensus.body(text)) or not ocr_consensus.is_cjk(text):
        return ""
    glyphs = len(column.glyphs)
    return text if glyphs * 0.6 - 1 <= n <= glyphs * 1.4 + 1 else ""


async def _ask_view(job: Job, view: Image.Image, prompt: str) -> str:
    data = await engine.chat_json(job, prompt, media=[_png_of(view, 2048)], role="recognizer")
    return str(data.get("text") or "") if isinstance(data, dict) else ""


async def _group_readings(job: Job, columns: list[column_view.Column]) -> list[list[str]]:
    """같은 말풍선의 칸을 함께 보여 주고 칸마다 후보를 받는다. 줄 수가 다르면 버린다."""
    found: list[list[str]] = [[] for _ in columns]
    if not 2 <= len(columns) <= 6 or any(len(c.glyphs) > 24 for c in columns):
        return found
    for target, gap in _GROUP_VIEWS:
        view = column_view.group_view(columns, target, gap)
        data = await engine.chat_json(job, _group_prompt(len(columns)), media=[_png_of(view, 2048)], role="recognizer")
        lines = data.get("lines") if isinstance(data, dict) else None
        if not isinstance(lines, list) or len(lines) != len(columns):
            continue
        for i, (line, column) in enumerate(zip(lines, columns)):
            text = _usable(str(line), column)
            if text:
                found[i].append(text)
    return found


def _first_readings(firsts: list[str], agreed: str) -> list[ocr_consensus.Cand]:
    """화면 첫 읽기 중 이 칸과 같은 줄로 보이는 후보. 같은 글은 한 번만 센다."""
    seen: set[str] = set()
    out: list[ocr_consensus.Cand] = []
    for raw in firsts:
        text = ocr_consensus.tidy(raw)
        key = ocr_consensus.core(text)
        if key in seen or _odd_ocr(ocr_consensus.body(text)):
            continue
        seen.add(key)
        if ocr_consensus.similarity(text, agreed) >= 0.6:
            out.append((text, 0.75 if _doubled_kana(text) else 1.5))
    return out[:3]


async def _consensus_column(
    job: Job,
    column: column_view.Column,
    context: list[str],
    firsts: list[str],
) -> str:
    """여러 그림에서 읽은 실제 후보를 글자별로 비교해 한 칸의 글을 정한다. 후보가 모자라면 빈 글."""
    cands: list[ocr_consensus.Cand] = []
    for i, (target, gap, per_row, prompt) in enumerate(_ROW_VIEWS):
        if i == 3 and len(cands) == 3 and len({ocr_consensus.core(t) for t, _ in cands}) == 1:
            key = ocr_consensus.core(cands[0][0])
            if all(ocr_consensus.core(t) == key for t in context):
                break
        text = _usable(await _ask_view(job, column_view.sideways_view(column, target, gap, per_row), prompt), column)
        if text:
            cands.append((text, 1.0))
    if len(cands) < 2:
        return ""
    agreed, _ = ocr_consensus.consensus(cands)
    # 후보끼리 서로 다르면 글자를 잘못 나눈 것으로 보고 기존 방식으로 읽는다
    if sum(ocr_consensus.similarity(t, agreed) >= 0.7 for t, _ in cands) < 2:
        return ""
    # 함께 읽은 후보는 순서가 어긋날 수 있어 이 칸과 비슷할 때만 쓴다
    cands += [(t, 1.5) for t in context if ocr_consensus.similarity(t, agreed) >= 0.6]
    agreed, _ = ocr_consensus.consensus(cands)
    priors = _first_readings(firsts, agreed)
    cands += priors
    if len({ocr_consensus.core(t) for t, _ in cands}) > 1:
        upright = _usable(await _ask_view(job, column_view.upright_view(column), CONFIRM_PROMPT), column)
        if upright:
            cands.append((upright, 0.75))
    agreed, disputed = ocr_consensus.consensus(cands)
    if disputed:
        options = ocr_consensus.variants(agreed, disputed, cands)
        if len(options) > 1:
            picked = await _ask_view(job, column_view.sideways_view(column, 64, 1.2), _choice_prompt(options))
            picked = ocr_consensus.tidy(picked)
            if ocr_consensus.core(picked) in {ocr_consensus.core(o) for o in options}:
                agreed = ocr_consensus.adopt(agreed, picked, disputed)
    return ocr_consensus.fit_small_kana(
        agreed, column_view.offset_glyphs(column), [g.turned for g in column.glyphs]
    )


async def _consensus_bands(
    job: Job,
    img: Image.Image,
    groups: list[list[tuple[int, int, int, int]]],
    firsts: list[str],
) -> dict[tuple[int, int, int, int], str]:
    if not any(ocr_consensus.is_cjk(t) for t in firsts):
        return {}
    done: dict[tuple[int, int, int, int], str] = {}
    for group in groups:
        ordered = sorted(group, key=lambda b: -b[0])
        cols = [(b, await asyncio.to_thread(column_view.read_column, img, b)) for b in ordered]
        cols = [(b, c) for b, c in cols if c is not None]
        context = await _group_readings(job, [c for _, c in cols])
        for (box, column), ctx in zip(cols, context):
            text = await _consensus_column(job, column, ctx, firsts)
            if text:
                done[box] = text
    return done


async def _reread_caption_bands(
    job: Job,
    img: Image.Image,
    blocks: list[tuple[str, tuple | None]],
    firsts: list[str] | None = None,
) -> list[tuple[str, tuple | None]]:
    """말풍선·화면 끝 자막은 칸마다 다시 읽는다. 옆 칸과 섞인 줄은 그 칸의 글로 바꾼다."""
    ocr_boxes = [box for _, box in blocks if box is not None]
    W, _H = img.size
    raw = caption_bands(img, ocr_boxes)
    groups: list[list[tuple[int, int, int, int]]] = []
    for band in raw:
        placed = False
        for group in groups:
            if any(abs(band[0] - other[0]) < 48 and abs(band[1] - other[1]) < 80 for other in group):
                group.append(band)
                placed = True
                break
        if not placed:
            groups.append([band])
    bands: list[tuple[int, int, int, int]] = []
    for group in groups:
        overlaps = any(box_iou(band, box) >= 0.08 for band in group for box in ocr_boxes)
        edge = any(
            (band[0] <= W * 0.1 or band[2] >= W * 0.9) and band[3] - band[1] > (band[2] - band[0]) * 2
            for band in group
        )
        if overlaps or edge:
            bands.extend(group)
    if not bands:
        return blocks
    rebuilt: list[tuple[str, tuple | None]] = []
    agreed_bands = await _consensus_bands(
        job, img, [g for g in groups if g[0] in bands], firsts or [text for text, _ in blocks]
    )
    for box in bands:
        if box in agreed_bands:
            rebuilt.append((agreed_bands[box], box))
            continue
        crop_text = await _read_crop(job, img, box)
        if len(_norm_text(crop_text)) < 2:
            continue
        confirm = await _confirm_crop(job, img, box)
        votes = [crop_text]
        if confirm:
            votes.append(confirm)
        if confirm and _norm_text(confirm) != _norm_text(crop_text):
            third = await _confirm_crop(job, img, box)
            if third:
                votes.append(third)
        crop_vote = _choose_reading(votes)
        crop_vote = _prefer_against_first(votes, blocks, crop_vote)
        priors = _band_priors(blocks, box, crop_vote) + _page_priors(blocks, crop_vote)
        agreed = _agree_reading(votes, priors)
        if agreed:
            crop_vote = agreed
        elif _readings_disagree([crop_vote, *priors]):
            close_priors = [
                prior
                for prior in priors
                if _close_reading(prior, crop_vote) or _missing_affix(crop_vote, prior) or _missing_affix(prior, crop_vote)
            ]
            picked = await _confirm_choice(job, img, box, [crop_vote, *votes, *close_priors])
            if picked:
                votes.append(picked)
                crop_vote = _choose_reading(votes)
                crop_vote = _prefer_against_first(votes, blocks, crop_vote)
                priors = _band_priors(blocks, box, crop_vote) + _page_priors(blocks, crop_vote)
                agreed = _agree_reading(votes, priors)
                if agreed:
                    crop_vote = agreed
        if _doubled_kana(crop_vote):
            again = await _confirm_crop(job, img, box)
            if again and not _doubled_kana(again) and _close_reading(crop_vote, again):
                crop_vote = again
        text = _merge_spelling(priors, crop_vote)
        text = _drop_mixed_neighbor(text, priors, blocks)
        if _odd_ocr(text):
            clean_votes = [vote for vote in votes if vote and not _odd_ocr(vote)]
            if clean_votes:
                text = _choose_reading(clean_votes)
            else:
                clean_priors = [prior for prior in priors if prior and not _odd_ocr(prior)]
                if clean_priors:
                    text = _choose_reading(clean_priors)
        text = _unstutter_from_first(text, blocks)
        if _too_short_for_column(text, box):
            again = await _confirm_crop(job, img, box)
            if again and len(_norm_text(again)) > len(_norm_text(text)):
                text = _merge_spelling(priors + [text], again)
        if _odd_ocr(text):
            retry = await _read_crop(job, img, box)
            if retry and not _odd_ocr(retry):
                text = retry
            else:
                boxed = [
                    _clean_crop_text(prior)
                    for prior, prior_box in blocks
                    if prior_box == box and prior and not _odd_ocr(prior)
                ]
                if boxed:
                    text = _choose_reading(boxed)
        if text and not _odd_ocr(text) and len(_norm_text(text)) >= 2:
            rebuilt.append((text, box))
    regions = [
        (
            min(band[0] for band in group) - 8,
            min(band[1] for band in group) - 8,
            max(band[2] for band in group) + 8,
            max(band[3] for band in group) + 8,
        )
        for group in groups
        if any(band in bands for band in group)
    ]
    for text, box in blocks:
        if box is None:
            rebuilt.append((text, box))
            continue
        cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
        if any(rx0 <= cx <= rx1 and ry0 <= cy <= ry1 for rx0, ry0, rx1, ry1 in regions):
            continue
        if any(box_iou(box, band) >= 0.15 for band in bands):
            continue
        if any(_same_reading(text, kept) for kept, _ in rebuilt):
            continue
        rebuilt.append((text, box))
    return rebuilt or blocks


async def read_blocks(
    job: Job,
    img: Image.Image,
    *,
    tiles: bool,
    label: str,
    reread: bool = True,
    progress: tuple[int, int] | None = None,
) -> tuple[list[tuple[str, tuple | None]], str]:
    """한 화면의 글자를 빠짐없이 모은다. 전체 → 빠뜨린 줄 → 큰 그림은 반쪽으로 나눈 추가 읽기.

    reread 가 꺼져 있고 첫 읽기에서 글자가 없으면 다시 읽지 않는다. 영상 빈 화면용이다.
    """
    kept: list[tuple[str, tuple | None]] = []
    firsts: list[str] = []  # 상자가 겹쳐 버려진 읽기도 칸 비교 후보로 남긴다
    hints: list[str] = []
    lang = "und"
    origins = ocr_views(img.size) if tiles else [(0, 0, img.size[0], img.size[1])]
    who = engine.label(job)
    current, total = progress if progress else (None, None)
    for index, origin in enumerate(origins):
        step = "글자 인식 중" if index == 0 else "화면을 나눠 글자를 읽는 중"
        job.set_stage("ocr", f"{step} ({who}){label}", current, total)
        data = await _scan(job, img, origin, OCR_PROMPT)
        detected = str(data.get("lang") or "und")
        if lang in ("", "und") and detected not in ("", "und"):
            lang = detected
        hint = flow_hint(data)
        if hint:
            hints.append(hint)
        scanned = _blocks_from(data, origin)
        firsts += [text for text, _ in scanned]
        _absorb(img, kept, scanned)
        if index == 0 and (reread or kept):
            job.set_stage("ocr", f"빠뜨린 글자를 다시 읽는 중 ({who}){label}", current, total)
            again = await _scan(job, img, origin, _missing_prompt([text for text, _ in kept]))
            detected = str(again.get("lang") or "und")
            if lang in ("", "und") and detected not in ("", "und"):
                lang = detected
            extra = _blocks_from(again, origin)
            firsts += [text for text, _ in extra]
            if kept:
                extra = [(text, box) for text, box in extra if box is not None]
            again_hint = flow_hint(again)
            if again_hint:
                hints.append(again_hint)
            _absorb(img, kept, extra)
    hint = None
    if hints.count("vertical") > hints.count("horizontal"):
        hint = "vertical"
    elif hints.count("horizontal") > hints.count("vertical"):
        hint = "horizontal"
    kept = dedupe_blocks(kept)
    ordered, flow = order_blocks(kept, hint)
    ordered = dedupe_blocks(ordered)
    if flow == "vertical":
        job.set_stage("ocr", f"세로쓰기 순서로 정렬 중 ({who}){label}", current, total)
    if tiles:
        job.set_stage("ocr", f"말풍선 칸을 다시 읽는 중 ({who}){label}", current, total)
        ordered = await _reread_caption_bands(job, img, ordered, firsts)
        ordered, flow = order_blocks(ordered, flow)
        ordered = dedupe_blocks(ordered)
    elif flow == "vertical":
        job.set_stage("ocr", f"세로 칸을 다시 읽는 중 ({who}){label}", current, total)
        reread: list[tuple[str, tuple | None]] = []
        for text, box in ordered:
            if box is not None and box[3] - box[1] > (box[2] - box[0]) * 1.25:
                again = await _read_crop(job, img, box)
                if len(_norm_text(again)) >= 2:
                    text = _choose_reading([text, again])
            reread.append((text, box))
        ordered = dedupe_blocks(reread)
    return ordered, lang


async def _one_image(job: Job, path: Path, index: int, total: int) -> tuple[str, str, str]:
    label = f" ({index}/{total})" if total > 1 else ""
    job.set_stage("prepare", f"이미지 준비 중{label}", index, total)
    img = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    blocks, detected_lang = await read_blocks(job, img, tiles=True, label=label, progress=(index, total))
    detected = job.source_lang if job.source_lang != "auto" else detected_lang

    job.set_stage("translate", f"번역 중{label}", index, total)
    translated = await translate_texts(job, [text for text, _ in blocks], job.source_lang, job.target_lang)

    job.set_stage("render", f"번역 이미지 만드는 중{label}", index, total)
    font_path, _ = font_for(job.target_lang)
    boxes = [TextBox(box, line) for (_, box), line in zip(blocks, translated) if box]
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
    if len(short) >= 4 and short in long and len(short) / len(long) >= 0.82:
        return True
    return SequenceMatcher(None, na, nb).ratio() >= 0.9


def same_scene_text(a: str, b: str) -> bool:
    """같은 장면의 자막인지. 한 줄만 다시 읽혀도, 철자가 조금만 달라도 한 번만 번역한다."""
    if _line_similar(a, b):
        return True
    la = [line for line in a.splitlines() if _norm_text(line)]
    lb = [line for line in b.splitlines() if _norm_text(line)]
    if not la or not lb:
        return False
    return all(any(_line_similar(x, y) for y in lb) for x in la) or all(any(_line_similar(y, x) for x in la) for y in lb)


def _stutter_of(short: str, long: str) -> bool:
    """긴 쪽이 짧은 쪽에 같은 글자만 하나 더 끼워 넣은 읽기인지."""
    if len(long) != len(short) + 1:
        return False
    for i, ch in enumerate(long):
        if long[:i] + long[i + 1 :] != short:
            continue
        if (i > 0 and long[i - 1] == ch) or (i + 1 < len(long) and long[i + 1] == ch):
            return True
    return False


_SMALL_KANA = "ぁぃぅぇぉっゃゅょゎァィゥェォッャュョヮ"
_FOLD_SMALL = str.maketrans(_SMALL_KANA, "あいうえおつやゆよわアイウエオツヤユヨワ")


def _fold_small(text: str) -> str:
    return _norm_text(text).translate(_FOLD_SMALL)


def _small_kana_count(text: str) -> int:
    return sum(ch in _SMALL_KANA for ch in text)


def _readings_disagree(candidates: list[str]) -> bool:
    norms = {_norm_text(text) for text in candidates if len(_norm_text(text)) >= 2}
    return len(norms) >= 2


def _band_priors(
    blocks: list[tuple[str, tuple | None]],
    band: tuple[int, int, int, int],
    crop_text: str,
) -> list[str]:
    """같은 칸의 첫 읽기만 후보로 둔다. 옆 칸까지 걸친 긴 줄은 넣지 않는다."""
    priors: list[str] = []
    band_w = max(1, band[2] - band[0])
    for text, box in blocks:
        if not text or box is None:
            continue
        overlap = max(0, min(box[2], band[2]) - max(box[0], band[0]))
        if overlap <= 0:
            continue
        wide = (box[2] - box[0]) > band_w * 1.8
        cx = (box[0] + box[2]) / 2
        spatial = (not wide) and (band[0] - 6 <= cx <= band[2] + 6 or overlap / band_w >= 0.55)
        if spatial or (crop_text and _close_reading(text, crop_text) and overlap / band_w >= 0.45):
            priors.append(text)
    norms = {_norm_text(text) for text in priors}
    if len(norms) >= 3:
        return []
    return priors


def _page_priors(blocks: list[tuple[str, tuple | None]], crop_vote: str) -> list[str]:
    """칸 다시 읽기가 짧거나 비슷하면, 화면 첫 읽기에서 같은 줄 하나만 가져온다."""
    hits: list[str] = []
    crop_fold = _fold_small(crop_vote)
    for text, _box in blocks:
        if not text or not crop_vote:
            continue
        text_fold = _fold_small(text)
        suffix = (
            len(crop_fold) >= 3
            and text_fold.endswith(crop_fold)
            and 1 <= len(text_fold) - len(crop_fold) <= 3
        )
        tail = (
            _shared_tail(text, crop_vote) >= 6
            and min(len(text_fold), len(crop_fold)) >= 6
            and abs(len(text_fold) - len(crop_fold)) <= 3
        )
        if _same_band_reading(text, crop_vote) or suffix or tail:
            hits.append(text)
    uniq = []
    seen = set()
    for text in hits:
        cleaned = _clean_crop_text(text)
        key = _norm_text(cleaned)
        if key and key not in seen:
            seen.add(key)
            uniq.append(cleaned)
    if len(uniq) <= 1:
        return uniq
    ranked = sorted(
        uniq,
        key=lambda text: SequenceMatcher(None, _fold_small(text), _fold_small(crop_vote)).ratio(),
        reverse=True,
    )
    best = SequenceMatcher(None, _fold_small(ranked[0]), _fold_small(crop_vote)).ratio()
    second = SequenceMatcher(None, _fold_small(ranked[1]), _fold_small(crop_vote)).ratio()
    if best >= 0.84 and best - second >= 0.04:
        return [ranked[0]]
    return []


def _leading_kanji_lost(prior: str, crop: str) -> bool:
    """첫 읽기 앞 한자가 다시 읽기에서 가나로 바뀌고 뒤쪽이 같으면 첫 읽기를 살린다."""
    prior_c = _clean_crop_text(prior)
    crop_c = _clean_crop_text(crop)
    if not prior_c or not crop_c:
        return False
    if not (0x4E00 <= ord(prior_c[0]) <= 0x9FFF) or not (0x3040 <= ord(crop_c[0]) <= 0x30FF):
        return False
    if _shared_tail(prior_c, crop_c) < 6:
        return False
    if abs(len(_fold_small(prior_c)) - len(_fold_small(crop_c))) > 3:
        return False
    return _close_reading(prior_c, crop_c)


def _shared_tail(a: str, b: str) -> int:
    fa, fb = _fold_small(a), _fold_small(b)
    n = 0
    while n < min(len(fa), len(fb)) and fa[-1 - n] == fb[-1 - n]:
        n += 1
    return n


def _one_char_diff(a: str, b: str) -> bool:
    fa, fb = _fold_small(a), _fold_small(b)
    if len(fa) != len(fb) or len(fa) < 4:
        return False
    return sum(left != right for left, right in zip(fa, fb)) == 1


def _close_reading(a: str, b: str) -> bool:
    """같은 칸을 조금 다르게 읽은 것인지. 작은 가나를 큰 가나로 읽은 경우도 포함한다."""
    if _same_reading(a, b):
        return True
    fa, fb = _fold_small(a), _fold_small(b)
    if not fa or not fb:
        return False
    if fa == fb:
        return True
    short, long = (fa, fb) if len(fa) <= len(fb) else (fb, fa)
    if len(short) >= 3 and 1 <= len(long) - len(short) <= 3 and (long.endswith(short) or long.startswith(short)):
        return True
    if _one_char_diff(a, b):
        return True
    if _shared_tail(a, b) >= 6 and min(len(fa), len(fb)) >= 6 and abs(len(fa) - len(fb)) <= 3:
        return True
    if _is_subsequence(short, long) and 1 <= len(long) - len(short) <= 3 and len(short) >= 3:
        return True
    return min(len(fa), len(fb)) >= 4 and SequenceMatcher(None, fa, fb).ratio() >= 0.78


def _same_band_reading(a: str, b: str) -> bool:
    """같은 칸의 읽기인지. 옆 칸 조각이 긴 줄에 들어 있는 경우는 다른 줄로 본다."""
    if not _close_reading(a, b):
        return False
    fa, fb = _fold_small(a), _fold_small(b)
    short, long = (fa, fb) if len(fa) <= len(fb) else (fb, fa)
    if short and short in long and len(long) - len(short) > 2:
        return False
    return True


def _unstutter_from_first(text: str, blocks: list[tuple[str, tuple | None]]) -> str:
    """다시 읽기에만 같은 가나가 하나 더 있으면, 첫 읽기에 있는 짧은 형태를 쓴다."""
    cleaned = _clean_crop_text(text)
    norm = _norm_text(cleaned)
    for i, ch in enumerate(norm):
        if not ((i and norm[i - 1] == ch) or (i + 1 < len(norm) and norm[i + 1] == ch)):
            continue
        shorter = norm[:i] + norm[i + 1 :]
        if len(shorter) < 3:
            continue
        for prior, _box in blocks:
            if shorter and shorter in _norm_text(_clean_crop_text(prior)):
                tail = cleaned[len(cleaned.rstrip("…・.。:：")) :]
                return shorter + tail
    return cleaned


def _too_short_for_column(text: str, box: tuple[int, int, int, int]) -> bool:
    """세로 칸 높이에 비해 읽은 글자가 너무 적으면 앞글자가 빠진 것으로 본다."""
    width, height = box[2] - box[0], box[3] - box[1]
    if height <= width * 1.25:
        return False
    expect = max(3, int(height / max(12, width * 1.15)))
    return len(_norm_text(text)) < expect


def _doubled_kana(text: str) -> bool:
    prev = ""
    for ch in _norm_text(text):
        if ch == prev and ("\u3040" <= ch <= "\u30ff"):
            return True
        prev = ch
    return False


def _missing_affix(short: str, long: str) -> bool:
    """짧은 쪽이 긴 쪽에서 앞이나 뒤 글자만 빠진 읽기인지."""
    sf, lf = _fold_small(short), _fold_small(long)
    if len(sf) < 3 or not (1 <= len(lf) - len(sf) <= 3):
        return False
    return lf.startswith(sf) or lf.endswith(sf)


def _is_subsequence(short: str, long: str) -> bool:
    if not short or len(short) > len(long):
        return False
    i = 0
    for ch in long:
        if ch == short[i]:
            i += 1
            if i == len(short):
                return True
    return False


def _prefer_against_first(
    votes: list[str],
    blocks: list[tuple[str, tuple | None]],
    current: str,
) -> str:
    """다시 읽기끼리 다르면, 글자가 덜 빠지고 첫 읽기에 더 가까운 쪽을 고른다."""
    pool = [_clean_crop_text(text) for text in votes if len(_norm_text(text)) >= 2]
    if not pool:
        return current
    complete = current
    for text in pool:
        if _missing_affix(complete, text) and not _odd_ocr(text):
            complete = text
    firsts = [_clean_crop_text(text) for text, _ in blocks if text]
    scored: list[tuple[float, str]] = []
    for text in pool:
        best = 0.0
        for prior in firsts:
            if _close_reading(prior, text) or _close_reading(prior, complete):
                best = max(best, SequenceMatcher(None, _fold_small(prior), _fold_small(text)).ratio())
        scored.append((best, text))
    scored.sort(key=lambda item: item[0], reverse=True)
    if scored and scored[0][0] >= 0.84:
        candidate = scored[0][1]
        if _missing_affix(candidate, complete):
            return complete
        return candidate
    return complete


def _merge_spelling(priors: list[str], crop_vote: str) -> str:
    """칸의 글은 다시 읽은 결과를 쓴다. 첫 읽기는 작은 가나·빠진 앞글자·다른 문자 체계만 보완한다."""
    matched = [text for text in priors if _same_band_reading(text, crop_vote)]
    if not matched:
        return crop_vote
    prior = _choose_reading(matched)
    if _odd_ocr(crop_vote) and not _odd_ocr(prior):
        return prior
    if _doubled_kana(crop_vote) and not _doubled_kana(prior) and _close_reading(prior, crop_vote):
        return prior
    if _leading_kanji_lost(prior, crop_vote):
        return prior
    crop_fold = _fold_small(crop_vote)
    prior_fold = _fold_small(prior)
    if len(crop_fold) >= 3 and prior_fold.endswith(crop_fold) and 1 <= len(prior_fold) - len(crop_fold) <= 3:
        if _small_kana_count(prior) >= _small_kana_count(crop_vote):
            return prior
    if (
        _is_subsequence(crop_fold, prior_fold)
        and 1 <= len(prior_fold) - len(crop_fold) <= 3
        and _small_kana_count(prior) >= _small_kana_count(crop_vote)
    ):
        return prior
    if _small_kana_count(prior) > _small_kana_count(crop_vote) and _close_reading(prior, crop_vote):
        filled = _fill_missing(prior, crop_vote)
        if _small_kana_count(filled) >= _small_kana_count(prior):
            return filled
        return prior
    filled = _fill_missing(prior, crop_vote)
    if filled != crop_vote:
        return filled
    return crop_vote


def _fill_missing(prior: str, crop: str) -> str:
    """첫 읽기에만 있는 빠진 글자는 채우고, 서로 다른 글자는 칸을 다시 읽은 쪽을 남긴다."""
    prior_c = _clean_crop_text(prior)
    crop_c = _clean_crop_text(crop)
    if not crop_c or not prior_c:
        return crop_c
    if _doubled_kana(prior_c) and not _doubled_kana(crop_c):
        return crop_c
    out: list[str] = []
    inserted = 0
    replaced = 0
    for tag, i1, i2, j1, j2 in SequenceMatcher(None, crop_c, prior_c).get_opcodes():
        if tag == "equal":
            out.append(crop_c[i1:i2])
        elif tag == "insert":
            inserted += j2 - j1
            out.append(prior_c[j1:j2])
        elif tag == "replace":
            replaced += max(i2 - i1, j2 - j1)
            crop_part, prior_part = crop_c[i1:i2], prior_c[j1:j2]
            if _fold_small(crop_part) == _fold_small(prior_part) and _small_kana_count(prior_part) > _small_kana_count(crop_part):
                out.append(prior_part)
            else:
                out.append(crop_part)
        else:
            out.append(crop_c[i1:i2])
    filled = "".join(out)
    if inserted == 0 or inserted > 4 or replaced > 3 or _doubled_kana(filled):
        return crop_c
    return filled


def _choose_reading(candidates: list[str]) -> str:
    """여러 읽기 중 다른 문자 체계가 없고, 다수가 같으며, 작은 가나를 살린 쪽을 고른다.

    특정 단어를 사전으로 바꾸지 않는다.
    """
    pool: list[str] = []
    for raw in candidates:
        text = _clean_crop_text(raw)
        if len(_norm_text(text)) >= 2:
            pool.append(text)
    if not pool:
        return ""
    clean = [text for text in pool if not _odd_ocr(text)]
    pool = clean or pool
    kept = [
        text
        for text in pool
        if not any(_stutter_of(_norm_text(other), _norm_text(text)) for other in pool)
    ]
    pool = kept or pool
    counts: dict[str, int] = {}
    for text in pool:
        key = _norm_text(text)
        counts[key] = counts.get(key, 0) + 1

    def rank(text: str) -> tuple:
        key = _norm_text(text)
        folded = _fold_small(text)
        small = _small_kana_count(text) if any(_fold_small(other) == folded for other in pool) else 0
        sim = sum(SequenceMatcher(None, key, _norm_text(other)).ratio() for other in pool)
        return (counts[key], small, sim, -len(key))

    winner = max(pool, key=rank)
    for text in pool:
        if _missing_affix(winner, text) and not _odd_ocr(text):
            winner = text
    folded = _fold_small(winner)
    mates = [text for text in pool if _fold_small(text) == folded]
    return max(mates, key=lambda text: (_small_kana_count(text), counts[_norm_text(text)]))


def _agree_reading(votes: list[str], priors: list[str]) -> str:
    """첫 읽기와 칸 다시 읽기가 같은 글이면 그 글을 쓴다."""
    vote_keys = {_norm_text(_clean_crop_text(text)) for text in votes if text}
    for prior in priors:
        cleaned = _clean_crop_text(prior)
        key = _norm_text(cleaned)
        if key and key in vote_keys and not _odd_ocr(cleaned):
            return cleaned
    return ""


def _drop_mixed_neighbor(
    text: str,
    priors: list[str],
    blocks: list[tuple[str, tuple | None]],
) -> str:
    """칸 다시 읽기에 옆 줄 글자가 붙었으면, 같은 칸의 첫 읽기를 남긴다."""
    crop = _clean_crop_text(text)
    crop_norm = _norm_text(crop)
    if not crop_norm:
        return crop
    others = [_norm_text(_clean_crop_text(other)) for other, _box in blocks if other]
    for prior in priors:
        prior_c = _clean_crop_text(prior)
        prior_norm = _norm_text(prior_c)
        if not prior_norm or len(crop_norm) < len(prior_norm) + 2:
            continue
        head = crop_norm[: len(prior_norm)]
        similar_head = (
            _close_reading(prior_c, head)
            or _one_char_diff(prior_c, head)
            or SequenceMatcher(None, _fold_small(prior_c), _fold_small(head)).ratio() >= 0.6
        )
        if not similar_head:
            continue
        extra = crop_norm[len(prior_norm) :]
        if extra and any(extra in other and other != prior_norm for other in others):
            return prior_c
    return crop


async def _confirm_choice(
    job: Job,
    img: Image.Image,
    box: tuple[int, int, int, int],
    candidates: list[str],
) -> str:
    uniq: list[str] = []
    seen: set[str] = set()
    for raw in candidates:
        text = _clean_crop_text(raw)
        key = _norm_text(text)
        if key and key not in seen and not _odd_ocr(text):
            seen.add(key)
            uniq.append(text)
    if len(uniq) < 2:
        return ""
    crop = _crop_image(img, box)
    data = await engine.chat_json(job, _choice_prompt(uniq), media=[_png_of(crop, 2048)], role="recognizer")
    return _clean_crop_text(str(data.get("text") or ""))


async def _confirm_crop(job: Job, img: Image.Image, box: tuple[int, int, int, int]) -> str:
    crop = _crop_image(img, box)
    data = await engine.chat_json(job, CONFIRM_PROMPT, media=[_png_of(crop, 2048)], role="recognizer")
    return _clean_crop_text(str(data.get("text") or ""))


def _prefer_text(old: str, new: str) -> str:
    no, nn = _norm_text(old), _norm_text(new)
    if _stutter_of(no, nn):
        return old
    if _stutter_of(nn, no):
        return new
    return new if len(nn) > len(no) else old


def _same_reading(a: str, b: str) -> bool:
    """같은 줄을 다시 읽은 것인지. 철자가 조금 달라도, 짧은 조각이 긴 줄에 들어 있어도 같다."""
    na, nb = _norm_text(a), _norm_text(b)
    if not na or not nb:
        return False
    if na == nb:
        return True
    short, long = (na, nb) if len(na) <= len(nb) else (nb, na)
    if len(short) >= 4 and short in long:
        return True
    return min(len(na), len(nb)) >= 6 and SequenceMatcher(None, na, nb).ratio() >= 0.82


def _boxes_same_spot(a: tuple | None, b: tuple | None) -> bool:
    """상자가 없거나, 겹치거나, 한 줄 높이 안으로 어긋난 상자는 같은 자리로 본다."""
    if a is None or b is None:
        return True
    if box_iou(a, b) > 0:
        return True
    acx, acy = (a[0] + a[2]) / 2, (a[1] + a[3]) / 2
    bcx, bcy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
    span_x = max(a[2] - a[0], b[2] - b[0], 1)
    span_y = max(a[3] - a[1], b[3] - b[1], 1)
    return abs(acx - bcx) <= span_x and abs(acy - bcy) <= span_y


def dedupe_blocks(blocks: list[tuple[str, tuple | None]]) -> list[tuple[str, tuple | None]]:
    """한 화면에서 같은 줄을 두 번 이상 읽은 결과를 한 줄로 줄인다. 멀리 떨어진 같은 문구는 남긴다."""
    kept: list[tuple[str, tuple | None]] = []
    for text, box in blocks:
        match = None
        for i, (old, old_box) in enumerate(kept):
            identical_sentence = _norm_text(text) == _norm_text(old) and len(_norm_text(text)) >= 8
            if _same_reading(text, old) and (_boxes_same_spot(box, old_box) or identical_sentence):
                match = i
                break
        if match is None:
            kept.append((text, box))
            continue
        old, old_box = kept[match]
        kept[match] = (_prefer_text(old, text), old_box or box)
    return kept


def clean_ocr_text(text: str) -> str:
    """줄바꿈만 정리한다. 짧거나 언어가 다른 줄도 빼지 않는다."""
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.IGNORECASE)
    lines = []
    for line in text.splitlines():
        line = normalize_ocr_line(line)
        if not line:
            continue
        same = next((i for i, old in enumerate(lines) if _same_reading(line, old)), None)
        if same is None:
            lines.append(line)
        else:
            lines[same] = _prefer_text(lines[same], line)
    return "\n".join(lines)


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


def _frame_text(blocks: list[tuple[str, tuple | None]]) -> str:
    return clean_ocr_text("\n".join(text for text, _ in blocks if text))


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
            frame = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
            blocks, lang = await read_blocks(job, frame, tiles=False, reread=False, label="", progress=(i, len(frames)))
            text = _frame_text(blocks)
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
