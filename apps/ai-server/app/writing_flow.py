"""동아시아 글의 읽기 순서.

가로쓰기(현대 한국어·일본어, 서양 문장): 왼쪽에서 오른쪽, 다음 줄은 아래.
세로쓰기(한국어 세로쓰기, 일본어 縦書き): 칸은 위에서 아래, 다음 칸은 왼쪽.
첫 칸은 오른쪽 위다. W3C writing-mode vertical-rl 과 같다.
"""
from statistics import median

Flow = str  # "horizontal" | "vertical"


def flow_hint(data: dict) -> str | None:
    raw = str(data.get("flow") or "").strip().lower()
    if raw in ("horizontal", "vertical"):
        return raw
    return None


def _size(box: tuple[int, int, int, int]) -> tuple[int, int]:
    x0, y0, x1, y1 = box
    return max(1, x1 - x0), max(1, y1 - y0)


def _cx(box: tuple[int, int, int, int]) -> float:
    return (box[0] + box[2]) / 2


def _cy(box: tuple[int, int, int, int]) -> float:
    return (box[1] + box[3]) / 2


def _nearest_gap(boxed: list[tuple[str, tuple]], axis: str) -> float | None:
    """같은 줄(오른쪽) 또는 같은 칸(아래)에서 가장 가까운 이웃까지의 거리."""
    widths = [_size(box)[0] for _, box in boxed]
    heights = [_size(box)[1] for _, box in boxed]
    med_w, med_h = median(widths), median(heights)
    gaps: list[float] = []
    for i, (_, box) in enumerate(boxed):
        cx, cy = _cx(box), _cy(box)
        best: float | None = None
        for j, (_, other) in enumerate(boxed):
            if i == j:
                continue
            ocx, ocy = _cx(other), _cy(other)
            if axis == "down":
                if abs(ocx - cx) > med_w * 0.65:
                    continue
                dist = ocy - cy
            else:
                if abs(ocy - cy) > med_h * 0.65:
                    continue
                dist = ocx - cx
            if dist <= 1:
                continue
            if best is None or dist < best:
                best = dist
        if best is not None:
            gaps.append(best)
    return float(median(gaps)) if gaps else None


def detect_flow(blocks: list[tuple[str, tuple | None]], hint: str | None = None) -> str:
    """상자 배치로 가로/세로를 가른다. 정사각 격자처럼 애매하면 모델이 준 hint 를 쓴다."""
    boxed = [(text, box) for text, box in blocks if box is not None]
    if len(boxed) < 2:
        return "vertical" if hint == "vertical" else "horizontal"
    aspects = [_size(box)[1] / _size(box)[0] for _, box in boxed]
    med_aspect = median(aspects)
    if med_aspect >= 1.45:
        return "vertical"
    if med_aspect <= 0.75:
        return "horizontal"
    down = _nearest_gap(boxed, "down")
    right = _nearest_gap(boxed, "right")
    if down is not None and right is not None:
        if down < right * 0.85:
            return "vertical"
        if right < down * 0.85:
            return "horizontal"
        if hint in ("vertical", "horizontal"):
            return hint
        ys = [_cy(box) for _, box in boxed]
        xs = [_cx(box) for _, box in boxed]
        if (max(ys) - min(ys)) > (max(xs) - min(xs)) * 1.25:
            return "vertical"
        return "horizontal"
    if down is not None:
        return "vertical"
    if right is not None:
        return "horizontal"
    return "vertical" if hint == "vertical" else "horizontal"


def _overlap_ratio(a0: int, a1: int, b0: int, b1: int) -> float:
    overlap = max(0, min(a1, b1) - max(a0, b0))
    return overlap / max(1, min(a1 - a0, b1 - b0))


def _cluster_axis(
    items: list[tuple[str, tuple]],
    start,
    end,
    center,
    tol: float,
) -> list[list[tuple[str, tuple]]]:
    """같은 칸·줄은 중심이 가깝고, 좁은 쪽 기준으로 자리도 겹칠 때만 묶는다."""
    ordered = sorted(items, key=center)
    groups: list[list[tuple[str, tuple]]] = []
    centers: list[float] = []
    for item in ordered:
        value = center(item)
        placed = False
        if groups and abs(value - centers[-1]) <= tol:
            prev = groups[-1][-1][1]
            box = item[1]
            if _overlap_ratio(start(prev), end(prev), start(box), end(box)) >= 0.35:
                groups[-1].append(item)
                centers[-1] = sum(center(piece) for piece in groups[-1]) / len(groups[-1])
                placed = True
        if not placed:
            groups.append([item])
            centers.append(value)
    return groups


def _cluster(items: list[tuple[str, tuple]], center, tol: float) -> list[list[tuple[str, tuple]]]:
    ordered = sorted(items, key=center)
    groups: list[list[tuple[str, tuple]]] = []
    centers: list[float] = []
    for item in ordered:
        value = center(item)
        if groups and abs(value - centers[-1]) <= tol:
            groups[-1].append(item)
            centers[-1] = sum(center(piece) for piece in groups[-1]) / len(groups[-1])
        else:
            groups.append([item])
            centers.append(value)
    return groups


def _cjk_token(text: str) -> bool:
    for ch in text:
        code = ord(ch)
        if ch.isspace():
            continue
        hangul = 0xAC00 <= code <= 0xD7A3 or 0x1100 <= code <= 0x11FF or 0x3130 <= code <= 0x318F
        kana = 0x3040 <= code <= 0x30FF
        cjk = 0x4E00 <= code <= 0x9FFF
        if not (hangul or kana or cjk):
            return False
    return True


def _join(parts: list[str]) -> str:
    if parts and all(_cjk_token(part) for part in parts):
        return "".join(parts)
    return " ".join(parts)


def _should_join(group: list[tuple[str, tuple]]) -> bool:
    if len(group) < 2:
        return False
    shorts = sum(1 for text, _ in group if len(text.strip()) <= 2)
    return shorts / len(group) >= 0.6


def _union(group: list[tuple[str, tuple]]) -> tuple[int, int, int, int]:
    return (
        min(box[0] for _, box in group),
        min(box[1] for _, box in group),
        max(box[2] for _, box in group),
        max(box[3] for _, box in group),
    )


def _collapse(groups: list[list[tuple[str, tuple]]]) -> list[tuple[str, tuple]]:
    lines: list[tuple[str, tuple]] = []
    for group in groups:
        if _should_join(group):
            ordered = group
            lines.append((_join([text for text, _ in ordered]), _union(ordered)))
        else:
            lines.extend(group)
    return lines


def _order_vertical(boxed: list[tuple[str, tuple]]) -> list[tuple[str, tuple]]:
    med_w = median(_size(box)[0] for _, box in boxed)
    columns = _cluster_axis(
        boxed,
        lambda box: box[0],
        lambda box: box[2],
        lambda item: _cx(item[1]),
        med_w * 0.45,
    )
    columns.sort(key=lambda col: -median(_cx(box) for _, box in col))
    ordered: list[list[tuple[str, tuple]]] = []
    for column in columns:
        column.sort(key=lambda item: _cy(item[1]))
        ordered.append(column)
    return _collapse(ordered)


def _order_horizontal(boxed: list[tuple[str, tuple]]) -> list[tuple[str, tuple]]:
    med_h = median(_size(box)[1] for _, box in boxed)
    rows = _cluster_axis(
        boxed,
        lambda box: box[1],
        lambda box: box[3],
        lambda item: _cy(item[1]),
        med_h * 0.45,
    )
    rows.sort(key=lambda row: median(_cy(box) for _, box in row))
    ordered: list[list[tuple[str, tuple]]] = []
    for row in rows:
        row.sort(key=lambda item: _cx(item[1]))
        ordered.append(row)
    return _collapse(ordered)


def order_blocks(
    blocks: list[tuple[str, tuple | None]],
    hint: str | None = None,
) -> tuple[list[tuple[str, tuple | None]], str]:
    """읽기 순서로 정렬하고, 글자 단위로 쪼개진 칸·줄은 한 문장으로 합친다."""
    flow = detect_flow(blocks, hint)
    boxed = [(text, box) for text, box in blocks if box is not None]
    loose = [(text, box) for text, box in blocks if box is None]
    if not boxed:
        return list(blocks), "horizontal"
    ordered = _order_vertical(boxed) if flow == "vertical" else _order_horizontal(boxed)
    return ordered + loose, flow
