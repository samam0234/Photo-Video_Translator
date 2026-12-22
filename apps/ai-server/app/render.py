"""번역 이미지 그리기 — 원래 글자 영역을 배경색으로 덮고 그 위에 번역문을 맞춰 쓴다."""
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from statistics import median

from PIL import Image, ImageDraw, ImageFilter, ImageFont


@dataclass
class TextBox:
    box: tuple[int, int, int, int]  # x0, y0, x1, y1 (픽셀)
    text: str


def refine_box(img: Image.Image, box: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    """모델이 준 대략적인 좌표 주변에서 실제 글자(배경과 색이 다른 픽셀) 위치를 찾아 상자를 보정한다.

    측정 결과(Docs/find_debug/2026-12-09.md): gemma4:e4b 의 가로(x) 좌표는 정확하지만
    세로(y) 좌표는 최대 1~1.5 줄 어긋난다. 그래서
      1) 예측 상자 위아래로 넓게 탐색 영역을 잡고
      2) 윤곽선(edge)이 몰린 가로 띠 = 글자 줄 후보들을 찾은 뒤
      3) "가로 폭이 예측과 가장 비슷하고 가까운" 줄을 고른다.
    맞는 줄이 없으면 원래 좌표를 그대로 쓴다.
    """
    W, H = img.size
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    if w < 4 or h < 4:
        return box
    sx0, sx1 = max(0, int(x0 - 0.1 * w)), min(W, int(x1 + 0.1 * w))
    sy0, sy1 = max(0, int(y0 - 2.0 * h)), min(H, int(y1 + 0.8 * h))
    edges = (
        img.crop((sx0, sy0, sx1, sy1)).convert("L").filter(ImageFilter.FIND_EDGES).point(lambda v: 255 if v > 60 else 0)
    )
    edges = edges.crop((1, 1, edges.width - 1, edges.height - 1))  # 잘라낸 경계의 가짜 윤곽 제거
    sx0, sy0 = sx0 + 1, sy0 + 1
    rw, rh = edges.size
    if rw < 4 or rh < 4:
        return box

    # 행마다 윤곽 픽셀 비율 (잡티 점은 무시되도록 너비의 4% 이상일 때만 글자 행으로 봄)
    row_ratio = list(edges.resize((1, rh), Image.BOX).get_flattened_data())
    # 너비의 80% 이상이 윤곽인 행은 글자가 아니라 간판 테두리 같은 가로선이므로 제외
    rows = [255 * 0.04 <= v < 255 * 0.8 for v in row_ratio]
    gap_tol = max(2, int(0.15 * h))
    bands, start, last = [], None, None
    for y, on in enumerate(rows):
        if on:
            if start is None:
                start = y
            elif y - last > gap_tol:
                bands.append((start, last + 1))
                start = y
            last = y
    if start is not None:
        bands.append((start, last + 1))

    best, best_score = None, -9.0
    for b0, b1 in bands:
        bh = b1 - b0
        if bh < 0.15 * h or bh > 2.2 * h:  # 모델 상자가 실제 글자보다 4배 이상 큰 경우도 있음
            continue
        col_ratio = list(edges.crop((0, b0, rw, b1)).resize((rw, 1), Image.BOX).get_flattened_data())
        # 줄 위·아래로도 이어지는 세로선(간판 테두리)은 글자가 아니므로 제외
        lines: set[int] = set()
        if b0 >= 4 and b1 + 4 <= rh:
            up = edges.crop((0, b0 - 4, rw, b0)).resize((rw, 1), Image.BOX).get_flattened_data()
            down = edges.crop((0, b1, rw, b1 + 4)).resize((rw, 1), Image.BOX).get_flattened_data()
            lines = {x for x, (u, d) in enumerate(zip(up, down)) if u > 0 and d > 0}
        cols = [x for x, v in enumerate(col_ratio) if v * bh >= 255 * max(1, 0.05 * bh) and x not in lines]
        if not cols:
            continue
        cx0, cx1 = cols[0], cols[-1] + 1
        # 아래로 내려오는 획(g, y, p)·위 점은 윤곽이 적어 빠지기 쉬우므로 위아래를 조금 넓힘
        ext = int(0.15 * bh)
        b0, b1 = max(0, b0 - ext), min(rh, b1 + ext)
        width_match = min(cx1 - cx0, w) / max(cx1 - cx0, w)
        dist = abs((b0 + b1) / 2 + sy0 - (y0 + y1) / 2) / h
        score = width_match - 0.3 * dist
        if width_match >= 0.5 and score > best_score:
            best, best_score = (sx0 + cx0, sy0 + b0, sx0 + cx1, sy0 + b1), score
    return best or box


def _lum(pixel: tuple[int, ...]) -> float:
    return 0.299 * pixel[0] + 0.587 * pixel[1] + 0.114 * pixel[2]


def _search_window(box: tuple[int, int, int, int], size: tuple[int, int]) -> tuple[int, int, int, int]:
    """상자 주변을 보되, 화면 끝 글자는 가장자리까지 찾는다."""
    W, H = size
    x0, y0, x1, y1 = box
    w, h = max(1, x1 - x0), max(1, y1 - y0)
    pad_x, pad_y = max(24, int(w * 0.9)), max(24, int(h * 1.6))
    sx0, sy0 = max(0, x0 - pad_x), max(0, y0 - pad_y)
    sx1, sy1 = min(W, x1 + pad_x), min(H, y1 + pad_y)
    if x0 <= W * 0.08:
        sx0 = 0
    if x1 >= W * 0.92:
        sx1 = W
    if y0 <= H * 0.08:
        sy0 = 0
    if y1 >= H * 0.92:
        sy1 = H
    return sx0, sy0, sx1, sy1


def _caption_fill(
    img: Image.Image,
    box: tuple[int, int, int, int],
    window: tuple[int, int, int, int],
    bright: bool,
) -> set[tuple[int, int]] | None:
    """상자 안의 말풍선 바탕과 이어진 같은 바탕 픽셀을 모은다."""
    px = img.load()
    wx0, wy0, wx1, wy1 = window
    x0, y0, x1, y1 = box
    seeds: list[tuple[int, int]] = []
    for y in range(max(wy0, y0), min(wy1, y1), 2):
        for x in range(max(wx0, x0), min(wx1, x1), 2):
            lum = _lum(px[x, y])
            if (bright and lum >= 228) or (not bright and lum <= 36):
                seeds.append((x, y))
    if len(seeds) < 8:
        return None
    seen = set(seeds)
    queue = deque(seeds)
    while queue:
        x, y = queue.popleft()
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if not (wx0 <= nx < wx1 and wy0 <= ny < wy1) or (nx, ny) in seen:
                continue
            lum = _lum(px[nx, ny])
            if (bright and lum >= 228) or (not bright and lum <= 36):
                seen.add((nx, ny))
                queue.append((nx, ny))
    return seen if len(seen) >= 40 else None


def _caption_glyphs(
    img: Image.Image,
    caption: set[tuple[int, int]],
    bright: bool,
) -> list[tuple[int, int]]:
    """말풍선 안쪽의 글자 획. 테두리 선은 바탕에서 떨어져 있어 빠진다."""
    px = img.load()
    W, H = img.size
    xs = [p[0] for p in caption]
    ys = [p[1] for p in caption]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    row_floor = max(4, int((x1 - x0 + 1) * 0.18))
    solid_rows = {
        y
        for y in range(y0, y1 + 1)
        if sum(1 for x in range(x0, x1 + 1) if (x, y) in caption) >= row_floor
    }
    pts: list[tuple[int, int]] = []
    for y in range(y0, y1 + 1):
        if y not in solid_rows:
            continue
        for x in range(x0, x1 + 1):
            lum = _lum(px[x, y])
            if bright and lum >= 100:
                continue
            if not bright and lum <= 160:
                continue
            near = 0
            for dx, dy in ((3, 0), (-3, 0), (0, 3), (0, -3)):
                nx, ny = x + dx, y + dy
                if 0 <= nx < W and 0 <= ny < H and (nx, ny) in caption:
                    near += 1
            if near >= 2:
                pts.append((x, y))
    return pts


def _projection_bands(counts: list[int], origin: int, gap: int) -> list[tuple[int, int]]:
    """글자 획이 몰린 칸·줄. 사이가 비면 다른 칸으로 나눈다."""
    if not counts:
        return []
    peak = max(counts)
    floor = max(6, int(peak * 0.16))
    bands: list[tuple[int, int]] = []
    start = last = None
    empty = 0
    for i, count in enumerate(counts):
        if count >= floor:
            if start is None:
                start = i
            last = i
            empty = 0
        elif start is not None:
            empty += 1
            if empty > gap:
                bands.append((origin + start, origin + last + 1))
                start = last = None
                empty = 0
    if start is not None and last is not None:
        bands.append((origin + start, origin + last + 1))
    return bands


def _overlap_1d(a0: int, a1: int, b0: int, b1: int) -> int:
    return max(0, min(a1, b1) - max(a0, b0))


def _mostly_inside(inner: tuple[int, int, int, int], outer: tuple[int, int, int, int]) -> bool:
    ix0, iy0 = max(inner[0], outer[0]), max(inner[1], outer[1])
    ix1, iy1 = min(inner[2], outer[2]), min(inner[3], outer[3])
    inter = max(0, ix1 - ix0) * max(0, iy1 - iy0)
    area = max(1, (inner[2] - inner[0]) * (inner[3] - inner[1]))
    return inter / area >= 0.8


def _box_iou(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> float:
    ix0, iy0 = max(a[0], b[0]), max(a[1], b[1])
    ix1, iy1 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0, ix1 - ix0) * max(0, iy1 - iy0)
    if inter == 0:
        return 0.0
    area_a = max(1, (a[2] - a[0]) * (a[3] - a[1]))
    area_b = max(1, (b[2] - b[0]) * (b[3] - b[1]))
    return inter / (area_a + area_b - inter)


def _grow_caption(
    img: Image.Image,
    box: tuple[int, int, int, int],
) -> tuple[set[tuple[int, int]] | None, bool, tuple[int, int, int, int]]:
    """창 끝에 말풍선이 이어지면 창을 넓혀 칸 전체를 담는다."""
    W, H = img.size
    window = _search_window(box, (W, H))
    caption = None
    bright = True
    for _ in range(6):
        caption = _caption_fill(img, box, window, bright=True)
        bright = True
        if caption is None:
            caption = _caption_fill(img, box, window, bright=False)
            bright = False
        if caption is None:
            return None, True, window
        xs = [p[0] for p in caption]
        ys = [p[1] for p in caption]
        wx0, wy0, wx1, wy1 = window
        grew = False
        if min(ys) <= wy0 + 1 and wy0 > 0:
            wy0 = max(0, wy0 - 80)
            grew = True
        if max(ys) >= wy1 - 2 and wy1 < H:
            wy1 = min(H, wy1 + 80)
            grew = True
        if min(xs) <= wx0 + 1 and wx0 > 0:
            wx0 = max(0, wx0 - 80)
            grew = True
        if max(xs) >= wx1 - 2 and wx1 < W:
            wx1 = min(W, wx1 + 80)
            grew = True
        window = (wx0, wy0, wx1, wy1)
        if not grew:
            break
    return caption, bright, window


def _bands_from_glyphs(glyphs: list[tuple[int, int]], prefer_vertical: bool) -> list[tuple[int, int, int, int]]:
    if len(glyphs) < 12:
        return []
    gx0 = min(x for x, _ in glyphs)
    gx1 = max(x for x, _ in glyphs) + 1
    gy0 = min(y for _, y in glyphs)
    gy1 = max(y for _, y in glyphs) + 1
    vertical = prefer_vertical or (gy1 - gy0) > (gx1 - gx0) * 1.15
    boxes: list[tuple[int, int, int, int]] = []
    if vertical:
        counts = [0] * (gx1 - gx0)
        for x, _ in glyphs:
            counts[x - gx0] += 1
        bands = _projection_bands(counts, gx0, gap=3) or [(gx0, gx1)]
        for b0, b1 in bands:
            pts = [(x, y) for x, y in glyphs if b0 <= x < b1]
            if len(pts) < 10:
                continue
            boxes.append((min(x for x, _ in pts), min(y for _, y in pts), max(x for x, _ in pts) + 1, max(y for _, y in pts) + 1))
    else:
        counts = [0] * (gy1 - gy0)
        for _, y in glyphs:
            counts[y - gy0] += 1
        bands = _projection_bands(counts, gy0, gap=3) or [(gy0, gy1)]
        for b0, b1 in bands:
            pts = [(x, y) for x, y in glyphs if b0 <= y < b1]
            if len(pts) < 10:
                continue
            boxes.append((min(x for x, _ in pts), min(y for _, y in pts), max(x for x, _ in pts) + 1, max(y for _, y in pts) + 1))
    return boxes


def _pad_box(box: tuple[int, int, int, int], size: tuple[int, int], pad: int = 3) -> tuple[int, int, int, int]:
    W, H = size
    x0, y0, x1, y1 = box
    return max(0, x0 - pad), max(0, y0 - pad), min(W, x1 + pad), min(H, y1 + pad)


def caption_bands(img: Image.Image, boxes: list[tuple[int, int, int, int]]) -> list[tuple[int, int, int, int]]:
    """OCR 상자가 닿은 말풍선과 화면 끝 자막을 글자 칸·줄로 나눈다."""
    W, H = img.size
    seeds = list(boxes)
    edge = max(12, int(W * 0.08))
    seeds.append((0, 0, edge, H))
    seeds.append((W - edge, 0, W, H))
    found: list[tuple[int, int, int, int]] = []
    seen: list[tuple[int, int, int, int]] = []
    for seed in seeds:
        caption, bright, _window = _grow_caption(img, seed)
        if caption is None:
            continue
        xs = [p[0] for p in caption]
        ys = [p[1] for p in caption]
        region = (min(xs), min(ys), max(xs) + 1, max(ys) + 1)
        if any(_overlap_1d(region[0], region[2], old[0], old[2]) > 0 and _overlap_1d(region[1], region[3], old[1], old[3]) > 0 and abs(region[0] - old[0]) < 8 and abs(region[2] - old[2]) < 8 for old in seen):
            continue
        seen.append(region)
        glyphs = _caption_glyphs(img, caption, bright)
        prefer_vertical = (region[3] - region[1]) > (region[2] - region[0]) * 1.05
        for band in _bands_from_glyphs(glyphs, prefer_vertical):
            padded = _pad_box(band, (W, H))
            if padded[2] - padded[0] < 12 or padded[3] - padded[1] < 16:
                continue
            found.append(padded)
    kept: list[tuple[int, int, int, int]] = []
    for band in sorted(found, key=lambda box: (box[2] - box[0]) * (box[3] - box[1]), reverse=True):
        if any(_box_iou(band, old) >= 0.45 or _mostly_inside(band, old) for old in kept):
            continue
        kept.append(band)
    kept.sort(key=lambda box: (-((box[0] + box[2]) / 2), box[1]))
    return kept


def fit_text_box(img: Image.Image, box: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    """말풍선·자막 바탕에서 글자 칸을 다시 잡는다.

    모델 상자가 세로 칸의 일부만 가리키거나 옆 칸까지 넓으면, 같은 바탕 안의
    글자 획으로 칸을 나눈 뒤 원래 상자와 가장 많이 겹치는 칸을 고른다.
    바탕을 못 찾으면 가로줄 보정(`refine_box`)을 쓴다.
    """
    W, H = img.size
    x0, y0, x1, y1 = box
    if x1 - x0 < 4 or y1 - y0 < 4:
        return box
    caption, bright, _window = _grow_caption(img, box)
    if caption is None:
        if y1 - y0 > (x1 - x0) * 1.4:
            return box
        return refine_box(img, box)

    glyphs = _caption_glyphs(img, caption, bright)
    if len(glyphs) < 12:
        if y1 - y0 > (x1 - x0) * 1.4:
            return box
        return refine_box(img, box)

    gx0 = min(x for x, _ in glyphs)
    gx1 = max(x for x, _ in glyphs) + 1
    gy0 = min(y for _, y in glyphs)
    gy1 = max(y for _, y in glyphs) + 1
    vertical = (gy1 - gy0) > (gx1 - gx0) * 1.15 or (y1 - y0) > (x1 - x0) * 1.2
    if vertical:
        counts = [0] * (gx1 - gx0)
        for x, _ in glyphs:
            counts[x - gx0] += 1
        bands = _projection_bands(counts, gx0, gap=3)
        axis = "x"
    else:
        counts = [0] * (gy1 - gy0)
        for _, y in glyphs:
            counts[y - gy0] += 1
        bands = _projection_bands(counts, gy0, gap=3)
        axis = "y"
    if not bands:
        bands = [(gx0, gx1)] if vertical else [(gy0, gy1)]

    best = None
    best_score = -1
    for b0, b1 in bands:
        if axis == "x":
            band_pts = [(x, y) for x, y in glyphs if b0 <= x < b1]
            overlap = _overlap_1d(x0, x1, b0, b1)
        else:
            band_pts = [(x, y) for x, y in glyphs if b0 <= y < b1]
            overlap = _overlap_1d(y0, y1, b0, b1)
        if len(band_pts) < 10:
            continue
        score = overlap * 1000 + len(band_pts)
        if score > best_score:
            best_score = score
            best = band_pts
    if not best:
        best = glyphs

    nx0 = max(0, min(x for x, _ in best) - 3)
    ny0 = max(0, min(y for _, y in best) - 3)
    nx1 = min(W, max(x for x, _ in best) + 4)
    ny1 = min(H, max(y for _, y in best) + 4)
    if nx1 - nx0 < 4 or ny1 - ny0 < 4:
        return box
    return (nx0, ny0, nx1, ny1)


def _border_color(region: Image.Image) -> tuple[int, int, int]:
    """영역 테두리 픽셀의 중앙값 = 배경색 추정."""
    w, h = region.size
    px = region.load()
    pts = [px[x, 0] for x in range(w)] + [px[x, h - 1] for x in range(w)]
    pts += [px[0, y] for y in range(h)] + [px[w - 1, y] for y in range(h)]
    return tuple(int(median(p[i] for p in pts)) for i in range(3))


def _text_color(region: Image.Image, bg: tuple[int, int, int]) -> tuple[int, int, int]:
    """배경과 가장 다른 픽셀 = 원래 글자색 추정. 차이가 작으면 흑/백 중 대비가 큰 색."""
    small = region.resize((24, 24))
    far = max(small.get_flattened_data(), key=lambda p: sum((p[i] - bg[i]) ** 2 for i in range(3)))
    if sum((far[i] - bg[i]) ** 2 for i in range(3)) > 90**2:
        return tuple(far[:3])
    lum = 0.299 * bg[0] + 0.587 * bg[1] + 0.114 * bg[2]
    return (0, 0, 0) if lum > 140 else (255, 255, 255)


def _wrap(draw: ImageDraw.ImageDraw, text: str, font, max_w: int) -> list[str]:
    """공백 단위로 줄바꿈, 공백이 없는 언어(한중일)는 글자 단위로 줄바꿈."""
    lines: list[str] = []
    for para in text.split("\n"):
        tokens = para.split(" ") if " " in para else list(para)
        sep = " " if " " in para else ""
        cur = ""
        for tok in tokens:
            trial = f"{cur}{sep}{tok}" if cur else tok
            if draw.textlength(trial, font=font) <= max_w or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = tok
        lines.append(cur)
    return lines


def _fit(draw, text: str, font_path: Path, w: int, h: int):
    """상자 안에 들어가는 가장 큰 글자 크기를 찾는다."""
    lo, hi, best = 8, max(9, h), None
    while lo <= hi:
        size = (lo + hi) // 2
        font = ImageFont.truetype(str(font_path), size)
        lines = _wrap(draw, text, font, w)
        line_h = size * 1.2
        widest = max(draw.textlength(l, font=font) for l in lines)
        if len(lines) * line_h <= h and widest <= w:
            best, lo = (font, lines, line_h), size + 1
        else:
            hi = size - 1
    if best is None:
        font = ImageFont.truetype(str(font_path), 8)
        best = (font, _wrap(draw, text, font, w), 8 * 1.2)
    return best


def _vertical_column(box: tuple[int, int, int, int]) -> bool:
    x0, y0, x1, y1 = box
    return (y1 - y0) > (x1 - x0) * 1.25


def _glyphs(text: str) -> list[str]:
    return [ch for ch in text if not ch.isspace()]


def _draw_column(draw, text: str, font_path: Path, box: tuple[int, int, int, int], fg: tuple[int, int, int]):
    """세로 칸 안에 글자를 위에서 아래로 한 자씩 쓴다."""
    glyphs = _glyphs(text)
    if not glyphs:
        return
    x0, y0, x1, y1 = box
    inner_w, inner_h = int((x1 - x0) * 0.9), int((y1 - y0) * 0.92)
    n = len(glyphs)
    lo, hi, best = 8, max(9, inner_h), None
    while lo <= hi:
        size = (lo + hi) // 2
        font = ImageFont.truetype(str(font_path), size)
        line_h = size * 1.15
        widest = max(draw.textlength(glyph, font=font) for glyph in glyphs)
        if n * line_h <= inner_h and widest <= inner_w:
            best, lo = (font, line_h), size + 1
        else:
            hi = size - 1
    if best is None:
        font = ImageFont.truetype(str(font_path), 8)
        line_h = 8 * 1.15
    else:
        font, line_h = best
    top = y0 + ((y1 - y0) - n * line_h) / 2
    for i, glyph in enumerate(glyphs):
        width = draw.textlength(glyph, font=font)
        draw.text((x0 + ((x1 - x0) - width) / 2, top + i * line_h), glyph, font=font, fill=fg)


def _dist(a: tuple[int, int, int], b: tuple[int, int, int]) -> int:
    return sum((a[i] - b[i]) ** 2 for i in range(3))


def _glyph_mask(region: Image.Image) -> Image.Image:
    """흐린 배경과 다른 획을 글자로 본다. 사진 무늬는 흐림 속에 남아 마스크에서 빠진다."""
    w, h = region.size
    radius = max(2, min(w, h) // 14)
    blurred = region.filter(ImageFilter.GaussianBlur(radius=radius))
    src, soft = region.load(), blurred.load()
    mask = Image.new("L", (w, h), 0)
    mp = mask.load()
    for y in range(h):
        for x in range(w):
            if _dist(src[x, y], soft[x, y]) > 26**2:
                mp[x, y] = 255
    return mask.filter(ImageFilter.MaxFilter(7))


def _inpaint(region: Image.Image, mask: Image.Image) -> Image.Image:
    """글자 획을 상하좌우에서 가장 가까운 배경 픽셀의 평균으로 메운다."""
    src, m = region.load(), mask.load()
    out = region.copy()
    dest = out.load()
    w, h = region.size
    limit = min(max(w, h), 64)
    for y in range(h):
        for x in range(w):
            if m[x, y] < 128:
                continue
            samples = []
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                xx, yy = x, y
                for _ in range(limit):
                    xx += dx
                    yy += dy
                    if not (0 <= xx < w and 0 <= yy < h):
                        break
                    if m[xx, yy] < 128:
                        samples.append(src[xx, yy])
                        break
            if samples:
                dest[x, y] = tuple(sum(sample[i] for sample in samples) // len(samples) for i in range(3))
    return out


def _caption_fill_color(region: Image.Image) -> tuple[int, int, int]:
    """좁은 칸은 테두리보다 안쪽의 밝은 바탕색을 쓴다. 말풍선이 회색 막대로 덮이지 않게 한다."""
    small = region.resize((16, 16))
    pixels = list(small.get_flattened_data())
    bright = [p for p in pixels if _lum(p) >= 180]
    if len(bright) >= 8:
        return tuple(int(median(p[i] for p in bright)) for i in range(3))
    dark = [p for p in pixels if _lum(p) <= 60]
    if len(dark) >= 8:
        return tuple(int(median(p[i] for p in dark)) for i in range(3))
    return _border_color(region)


def _cover_box(image: Image.Image, box: tuple[int, int, int, int]) -> tuple[int, int, int]:
    """글자 획만 주변 배경으로 메운다. 마스크가 상자를 거의 덮으면 테두리 색으로 채운다.

    반환값은 덮은 자리의 대표 배경색이다. 번역 글자색을 고를 때 쓴다.
    """
    x0, y0, x1, y1 = box
    region = image.crop((x0, y0, x1, y1))
    mask = _glyph_mask(region)
    covered = sum(1 for value in mask.get_flattened_data() if value >= 128)
    area = max(1, region.size[0] * region.size[1])
    if covered < area * 0.02 or covered > area * 0.82:
        bg = _caption_fill_color(region)
        ImageDraw.Draw(image).rectangle((x0, y0, x1, y1), fill=bg)
        return bg
    filled = _inpaint(region, mask)
    image.paste(filled, (x0, y0))
    small = filled.resize((12, 12))
    pixels = list(small.get_flattened_data())
    return tuple(int(median(pixel[i] for pixel in pixels)) for i in range(3))


def _readable_color(bg: tuple[int, int, int], preferred: tuple[int, int, int]) -> tuple[int, int, int]:
    if _dist(bg, preferred) >= 80**2:
        return preferred
    lum = 0.299 * bg[0] + 0.587 * bg[1] + 0.114 * bg[2]
    return (0, 0, 0) if lum > 140 else (255, 255, 255)


def render_translated(image: Image.Image, boxes: list[TextBox], font_path: Path) -> Image.Image:
    out = image.convert("RGB").copy()
    draw = ImageDraw.Draw(out)
    W, H = out.size
    for tb in boxes:
        x0, y0, x1, y1 = tb.box
        vertical = _vertical_column((x0, y0, x1, y1))
        if vertical:
            pad_x = max(4, int((x1 - x0) * 0.28))
            pad_y = max(3, int((y1 - y0) * 0.06))
        else:
            pad_x = pad_y = max(3, int(min(x1 - x0, y1 - y0) * 0.16))
        x0, y0 = max(0, x0 - pad_x), max(0, y0 - pad_y)
        x1, y1 = min(W, x1 + pad_x), min(H, y1 + pad_y)
        if vertical and x0 <= 6:
            x0 = 0
        if vertical and x1 >= W - 6:
            x1 = W
        if x1 - x0 < 4 or y1 - y0 < 4 or not tb.text.strip():
            continue
        region = out.crop((x0, y0, x1, y1))
        preferred = _text_color(region, _border_color(region))
        bg = _cover_box(out, (x0, y0, x1, y1))
        fg = _readable_color(bg, preferred)
        draw = ImageDraw.Draw(out)
        if vertical or _vertical_column((x0, y0, x1, y1)):
            _draw_column(draw, tb.text, font_path, (x0, y0, x1, y1), fg)
            continue
        inner_w, inner_h = int((x1 - x0) * 0.94), int((y1 - y0) * 0.9)
        font, lines, line_h = _fit(draw, tb.text, font_path, inner_w, inner_h)
        top = y0 + ((y1 - y0) - len(lines) * line_h) / 2
        for i, line in enumerate(lines):
            lw = draw.textlength(line, font=font)
            draw.text((x0 + ((x1 - x0) - lw) / 2, top + i * line_h), line, font=font, fill=fg)
    return out
