"""같은 칸을 여러 번 읽은 OCR 후보를 글자 단위로 맞춰 비교한다.

후보는 모두 실제 OCR 결과다. 결과의 글자는 그 자리에 실제로 읽힌 후보 글자에서만 고른다.
특정 단어를 사전으로 바꾸지 않는다.
"""
import re
from difflib import SequenceMatcher

SMALL = "ぁぃぅぇぉっゃゅょゎァィゥェォッャュョヮ"
LARGE = "あいうえおつやゆよわアイウエオツヤユヨワ"
TO_LARGE = str.maketrans(SMALL, LARGE)
TO_SMALL = str.maketrans(LARGE, SMALL)
# 작은 ゃゅょ 가 뒤따를 수 있는 い단 가나
_YOON_HEAD = set("きしちにひみりぎじぢびぴキシチニヒミリギジヂビピ")
_PUNCT = re.compile(r"[\s、。,.!?！？…・:：;；\"'「」『』()（）\[\]【】\-—~～〜♡♥♪⋯‥･︙⋮]")

Cand = tuple[str, float]


def _is_mark(ch: str) -> bool:
    return bool(_PUNCT.fullmatch(ch))


def body(text: str) -> str:
    return "".join(ch for ch in text if not _is_mark(ch))


def core(text: str) -> str:
    """비교용 글자. 문장 부호를 빼고 작은 가나를 큰 가나로 맞춘다."""
    return body(text).translate(TO_LARGE)


def similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, core(a), core(b), autojunk=False).ratio()


def is_cjk(text: str) -> bool:
    chars = body(text)
    if not chars:
        return False
    hits = sum(1 for ch in chars if "\u3040" <= ch <= "\u30ff" or "\u4e00" <= ch <= "\u9fff" or "\uac00" <= ch <= "\ud7a3")
    return hits >= len(chars) * 0.7


def tidy(text: str) -> str:
    """세로쓰기의 말줄임표가 여러 기호로 읽힌 것을 한 가지로 맞춘다."""
    text = "".join(text.split())
    text = re.sub(r"[・･⋯‥︙⋮]{2,}|[.．]{2,}|[:：;；]+[.．・]*|[.．]+[:：;；]+", "…", text)
    return re.sub(r"…+", "…", text)


def _align(base: str, other: str) -> tuple[list[str], list[str]]:
    """base 의 각 자리에 대응하는 other 글자와, 자리 사이에 끼어든 글자."""
    fb, fo = base.translate(TO_LARGE), other.translate(TO_LARGE)
    slots = [""] * len(base)
    gaps = [""] * (len(base) + 1)
    for tag, i1, i2, j1, j2 in SequenceMatcher(None, fb, fo, autojunk=False).get_opcodes():
        if tag == "insert":
            gaps[i1] += other[j1:j2]
        elif tag in ("equal", "replace"):
            # 길이가 다른 치환은 뒤쪽부터 맞춘다
            n = min(i2 - i1, j2 - j1)
            for k in range(1, n + 1):
                slots[i2 - k] = other[j2 - k]
            if j2 - j1 > n:
                gaps[i1] += other[j1:j2 - n]
    return slots, gaps


def _rebuild(text: str, repl: list[str], gaps: list[str] | None = None) -> str:
    out, k = [], 0
    for ch in text:
        if _is_mark(ch):
            out.append(ch)
            continue
        if gaps:
            out.append(gaps[k])
        out.append(repl[k])
        k += 1
        if gaps and k == len(repl):
            out.append(gaps[k])
    return "".join(out)


def consensus(cands: list[Cand]) -> tuple[str, dict[int, list[str]]]:
    """후보를 글자별로 맞춰 가중 다수결로 고른다.

    돌려주는 값: (합의문, 표 차이가 작은 자리 → 그 자리의 후보 글자)
    """
    cands = [(t, w) for t, w in cands if body(t) and w > 0]
    if not cands:
        return "", {}
    bodies = [body(t) for t, _ in cands]
    total = sum(w for _, w in cands)

    def support(i: int) -> tuple[float, float]:
        return (sum(w * similarity(bodies[i], b) for b, (_, w) in zip(bodies, cands)), cands[i][1])

    pivot = max(range(len(cands)), key=support)
    base = bodies[pivot]
    aligned = [(_align(base, b), w) for b, (_, w) in zip(bodies, cands)]

    gaps = []
    for k in range(len(base) + 1):
        votes: dict[str, float] = {}
        for (_, g), w in aligned:
            votes[g[k]] = votes.get(g[k], 0.0) + w
        best = max(votes, key=votes.get)
        gaps.append(best if votes[best] > total / 2 else "")

    chosen: list[str] = []
    disputed: dict[int, list[str]] = {}
    pos = 0
    for k in range(len(base)):
        pos += len(gaps[k])
        votes = {}
        for (s, _), w in aligned:
            key = s[k].translate(TO_LARGE)
            votes[key] = votes.get(key, 0.0) + w
        own = base[k].translate(TO_LARGE)
        ranked = sorted(votes, key=lambda c: (votes[c], c == own), reverse=True)
        best = ranked[0]
        if not best:
            chosen.append("")
            continue
        small = next((s[k] for (s, _), _w in aligned if s[k] in SMALL and s[k] and s[k].translate(TO_LARGE) == best), "")
        chosen.append(small or best)
        rivals = [c for c in ranked if c]
        if len(rivals) > 1 and votes[rivals[0]] - votes[rivals[1]] <= total * 0.3:
            disputed[pos] = rivals[:3]
        pos += 1
    return _rebuild(cands[pivot][0], chosen, gaps), disputed


def variants(agreed: str, disputed: dict[int, list[str]], cands: list[Cand]) -> list[str]:
    """표가 갈린 자리만 다른 실제 후보. 합의문과 같은 후보가 없으면 합의문을 맨 앞에 둔다."""
    a = core(agreed)
    weight: dict[str, float] = {a: 0.0}
    shown: dict[str, str] = {a: agreed}
    for text, w in cands:
        c = core(text)
        if len(c) != len(a):
            continue
        if all(x == y or y in disputed.get(i, []) for i, (x, y) in enumerate(zip(a, c))):
            weight[c] = weight.get(c, 0.0) + w
            shown.setdefault(c, text)
    order = sorted(weight, key=lambda c: (c != a, -weight[c]))
    return [shown[c] for c in order[:4]]


def adopt(agreed: str, picked: str, disputed: dict[int, list[str]]) -> str:
    """고른 후보의 글자를 표가 갈린 자리에만 반영한다."""
    a, p = body(agreed), body(picked)
    if len(a) != len(p):
        return agreed
    repl = [
        p[i] if p[i].translate(TO_LARGE) in disputed.get(i, []) and p[i].translate(TO_LARGE) != a[i].translate(TO_LARGE) else a[i]
        for i in range(len(a))
    ]
    return _rebuild(agreed, repl)


def fit_small_kana(text: str, offset: list[bool], marks: list[bool]) -> str:
    """글자 수가 그림의 글자 수와 맞을 때만, 오른쪽으로 치우친 자리의 やゆよ 를 작은 가나로 맞춘다."""
    chars = body(text)
    if len(chars) == len(offset):
        flags = offset
    else:
        flags = [o for o, m in zip(offset, marks) if not m]
        if len(chars) != len(flags):
            return text
    repl = [
        ch.translate(TO_SMALL) if flag and i > 0 and ch in "やゆよヤユヨ" and chars[i - 1] in _YOON_HEAD else ch
        for i, (ch, flag) in enumerate(zip(chars, flags))
    ]
    return _rebuild(text, repl)
