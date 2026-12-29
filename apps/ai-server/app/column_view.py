"""세로 칸 다시 읽기용 그림.

말풍선 바탕 안의 글자 획만 남겨 테두리와 그림을 빼고, 글자를 가로로 늘어놓은 그림도 만든다.
좁고 긴 세로 그림만 읽으면 앞 한자와 빠진 글자가 자주 틀리기 때문이다.
글자를 다시 그리지 않고 원본 픽셀만 옮긴다. 번역 이미지의 상자 좌표는 바꾸지 않는다.
"""
from collections import deque
from dataclasses import dataclass
from statistics import median

from PIL import Image, ImageChops, ImageOps

Box = tuple[int, int, int, int]


@dataclass
class Glyph:
    image: Image.Image  # 칸 폭 그대로 자른 글자 하나
    top: int
    ink: Box  # 칸 그림 안의 획 범위
    turned: bool  # 세로로 긴 선(ー, …)이라 가로로 돌릴 글자


@dataclass
class Column:
    image: Image.Image  # 글자 획만 남긴 세로 그림 (흰 바탕 검은 글자)
    glyphs: list[Glyph]
    center: float  # 글자 중심의 가로 위치
    size: float  # 보통 글자 하나의 크기


def _components(mask: bytearray, w: int, h: int):
    seen = bytearray(w * h)
    for start in range(w * h):
        if not mask[start] or seen[start]:
            continue
        seen[start] = 1
        queue = deque([start])
        comp = []
        while queue:
            i = queue.popleft()
            comp.append(i)
            x = i % w
            for j, ok in ((i - 1, x > 0), (i + 1, x < w - 1), (i - w, i >= w), (i + w, i < w * (h - 1))):
                if ok and mask[j] and not seen[j]:
                    seen[j] = 1
                    queue.append(j)
        yield comp


def _isolate(img: Image.Image, box: Box) -> Image.Image | None:
    """바탕에 둘러싸인 획만 남긴다. 바깥 그림과 이어진 테두리 선은 뺀다."""
    W, H = img.size
    x0, y0, x1, y1 = box
    margin = max(8, (x1 - x0) // 2)
    rx0, ry0, rx1, ry1 = max(0, x0 - margin), max(0, y0 - margin), min(W, x1 + margin), min(H, y1 + margin)
    r, g, b = img.crop((rx0, ry0, rx1, ry1)).convert("RGB").split()
    # 색 글자도 획으로 잡히도록 가장 어두운(어두운 바탕이면 가장 밝은) 채널을 쓴다
    dark = ImageChops.darker(ImageChops.darker(r, g), b)
    light = ImageChops.lighter(ImageChops.lighter(r, g), b)
    inner = (x0 - rx0, y0 - ry0, x1 - rx0, y1 - ry0)
    total = max(1, (x1 - x0) * (y1 - y0))
    if sum(dark.crop(inner).histogram()[225:]) >= total * 0.35:
        region = dark
    elif sum(light.crop(inner).histogram()[:40]) >= total * 0.35:
        region = ImageOps.invert(light)
    else:
        return None
    w, h = region.size
    data = region.tobytes()
    mask = bytearray(1 if v < 225 else 0 for v in data)
    out = bytearray(b"\xff" * (w * h))
    for comp in _components(mask, w, h):
        xs = [i % w for i in comp]
        ys = [i // w for i in comp]
        if min(xs) == 0 or max(xs) == w - 1 or min(ys) == 0 or max(ys) == h - 1:
            continue
        if max(xs) - min(xs) > (x1 - x0) * 1.3 or max(ys) - min(ys) > (x1 - x0) * 4:
            continue
        cx = (min(xs) + max(xs)) / 2 + rx0
        cy = (min(ys) + max(ys)) / 2 + ry0
        if not (x0 - 2 <= cx <= x1 + 2 and y0 - 2 <= cy <= y1 + 2):
            continue
        for i in comp:
            out[i] = data[i]
    clean = Image.frombytes("L", (w, h), bytes(out))
    bbox = ImageOps.invert(clean).getbbox()
    return clean.crop(bbox) if bbox else None


def _split_cells(clean: Image.Image) -> list[tuple[int, int]]:
    """위아래로 떨어진 획 조각을 글자 하나 크기로 묶는다 (こ, 三 처럼 나뉜 글자)."""
    w, h = clean.size
    data = clean.tobytes()
    profile = [sum(1 for v in data[y * w:(y + 1) * w] if v < 170) for y in range(h)]
    segs: list[list[int]] = []
    start = None
    for y, v in enumerate(profile + [0]):
        if v and start is None:
            start = y
        elif not v and start is not None:
            segs.append([start, y])
            start = None
    # 붙어 있는 글자는 획이 가장 적은 줄에서 나눈다
    parts: list[tuple[int, int]] = []
    for a, b in segs:
        n = round((b - a) / (w * 1.08))
        if b - a > w * 1.6 and n >= 2:
            cut = a
            for k in range(1, n):
                mid = a + (b - a) * k // n
                span = max(2, w // 4)
                lo, hi = max(cut + 1, mid - span), min(b - 1, mid + span)
                y = min(range(lo, hi + 1), key=lambda r: (profile[r], abs(r - mid)))
                parts.append((cut, y))
                cut = y
            parts.append((cut, b))
        else:
            parts.append((a, b))
    n = len(parts)
    best = [float("inf")] * (n + 1)
    prev = [0] * (n + 1)
    best[0] = 0.0
    for i in range(n):
        for j in range(i + 1, n + 1):
            length = parts[j - 1][1] - parts[i][0]
            if j > i + 1 and (length > w * 1.08 or parts[j - 1][0] - parts[j - 2][1] > w * 0.45):
                break
            cost = best[i] + 1.0 + max(0.0, length - w * 1.05) / w * 10
            if cost < best[j]:
                best[j], prev[j] = cost, i
    cells = []
    j = n
    while j > 0:
        i = prev[j]
        cells.append((parts[i][0], parts[j - 1][1]))
        j = i
    return cells[::-1]


def read_column(img: Image.Image, box: Box) -> Column | None:
    """세로 칸에서 글자 획을 떼어 낸다. 글자 칸으로 보기 어려우면 None."""
    if box[3] - box[1] <= (box[2] - box[0]) * 1.25 or (box[2] - box[0]) * (box[3] - box[1]) > 400_000:
        return None
    clean = _isolate(img, box)
    if clean is None or clean.width < 8:
        return None
    w = clean.width
    ink_map = ImageOps.invert(clean).point(lambda v: 255 if v > 85 else 0)
    glyphs: list[Glyph] = []
    for a, b in _split_cells(clean):
        bb = ink_map.crop((0, a, w, b)).getbbox()
        if not bb:
            continue
        ink = (bb[0], a + bb[1], bb[2], a + bb[3])
        iw, ih = ink[2] - ink[0], ink[3] - ink[1]
        turned = iw < w * 0.4 and ih > w * 0.55 and _is_line_mark(ink_map.crop(ink))
        glyphs.append(Glyph(clean.crop((0, a, w, b)), a, ink, turned))
    if len(glyphs) < 2 or len(glyphs) > 60:
        return None
    # 떼어 낸 획이 상자 폭의 일부뿐이면 글자를 놓친 것으로 본다
    if w < (box[2] - box[0]) * 0.5:
        return None
    body = [g for g in glyphs if not g.turned] or glyphs
    center = median((g.ink[0] + g.ink[2]) / 2 for g in body)
    sizes = sorted(max(g.ink[2] - g.ink[0], g.ink[3] - g.ink[1]) for g in body)
    size = sizes[int(len(sizes) * 0.75)] if len(sizes) > 1 else sizes[0]
    return Column(clean, glyphs, center, float(max(size, 1)))


def _is_line_mark(ink: Image.Image) -> bool:
    """세로로 놓인 ー 나 … 인지. り 처럼 두 획이 나란한 글자는 돌리지 않는다."""
    w, h = ink.size
    data = ink.tobytes()
    rows = [sum(1 for v in data[y * w:(y + 1) * w] if v) for y in range(h)]
    runs, on = 0, False
    for v in rows:
        if v and not on:
            runs += 1
        on = bool(v)
    if runs >= 3:
        return True
    return runs == 1 and sum(rows) >= w * h * 0.6


def _scale_for(column: Column, target: int) -> float:
    return max(1.0, min(5.0, target / column.size))


def _on_canvas(image: Image.Image, scale: float, min_ratio: float) -> Image.Image:
    """그림을 키우고 흰 여백을 둔다. 너무 길쭉하면 모델이 글자를 놓친다."""
    big = image.resize((max(1, int(image.width * scale)), max(1, int(image.height * scale))), Image.Resampling.BICUBIC)
    margin = 32
    W, H = big.width + 2 * margin, big.height + 2 * margin
    W = max(W, int(H * min_ratio))
    H = max(H, int(W * min_ratio))
    canvas = Image.new("L", (W, H), 255)
    canvas.paste(big, ((W - big.width) // 2, (H - big.height) // 2))
    return canvas.convert("RGB")


def upright_view(column: Column, target: int = 64) -> Image.Image:
    return _on_canvas(column.image, _scale_for(column, target), 0.5)


def sideways_view(column: Column, target: int = 64, gap: float = 1.15, per_row: int = 0) -> Image.Image:
    """세로 칸의 글자를 가로 한 줄로 늘어놓은 그림."""
    return _on_canvas(_sideways(column, gap, per_row), _scale_for(column, target), 0.4)


def group_view(columns: list[Column], target: int = 64, gap: float = 1.2) -> Image.Image:
    """같은 말풍선의 칸들을 가로줄로 바꿔 위에서 아래로 쌓는다. 첫 칸이 맨 위다."""
    rows = []
    for column in columns:
        sheet = _sideways(column, gap, 0)
        scale = _scale_for(column, target)
        rows.append(sheet.resize((int(sheet.width * scale), int(sheet.height * scale)), Image.Resampling.BICUBIC))
    page = Image.new("L", (max(r.width for r in rows), sum(r.height for r in rows)), 255)
    y = 0
    for row in rows:
        page.paste(row, (0, y))
        y += row.height
    return _on_canvas(page, 1.0, 0.4)


def _sideways(column: Column, gap: float, per_row: int) -> Image.Image:
    """세로 칸의 글자를 왼쪽에서 오른쪽으로 늘어놓는다.

    세로쓰기에서 오른쪽에 붙은 작은 가나는 가로쓰기에서 아래쪽에 오도록 자리를 옮긴다.
    """
    glyphs = column.glyphs
    per_row = per_row or (len(glyphs) if len(glyphs) <= 24 else 16)
    pitch = int(round(column.size * gap)) + 1
    line = int(column.size * 1.7)
    rows = (len(glyphs) + per_row - 1) // per_row
    cols = min(len(glyphs), per_row)
    pad = int(column.size // 2)
    sheet = Image.new("L", (pitch * cols + 2 * pad, line * rows + 2 * pad), 255)
    small = offset_glyphs(column)
    for i, g in enumerate(glyphs):
        r, c = divmod(i, per_row)
        piece = column.image.crop(g.ink)
        dx = dy = 0.0
        if g.turned:
            piece = piece.rotate(90, expand=True)
        elif small[i]:
            dy = (column.size - piece.height) / 2
            dx = -(column.size - piece.width) / 2
        else:
            dx = (g.ink[0] + g.ink[2]) / 2 - column.center
        cx = pad + c * pitch + pitch / 2 + dx
        cy = pad + r * line + line / 2 + dy
        sheet.paste(piece, (int(round(cx - piece.width / 2)), int(round(cy - piece.height / 2))))
    return sheet


def offset_glyphs(column: Column) -> list[bool]:
    """세로 칸에서 오른쪽으로 치우친 작은 글자인지. 세로쓰기의 작은 가나 자리다."""
    flags = []
    for g in column.glyphs:
        iw, ih = g.ink[2] - g.ink[0], g.ink[3] - g.ink[1]
        shift = (g.ink[0] + g.ink[2]) / 2 - column.center
        # 오른쪽 위 구석의 아주 작은 점(、。)은 작은 가나가 아니다
        extent = max(iw, ih)
        flags.append(not g.turned and shift >= column.size * 0.07 and column.size * 0.55 <= extent <= column.size * 0.9)
    return flags
