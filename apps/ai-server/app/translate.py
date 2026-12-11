"""로컬 LLM(gemma4:e4b)으로 텍스트 목록을 번역한 뒤, 원문에 맞게 한 번 다듬는다.

존댓말·반말은 모델 가중치를 다시 학습하지 않는다. 글자 인식·음성 인식과 같은 모델을 쓰기 때문이다.
대신 번역 호출마다 말투 판별과 예시(시스템 지시)를 넣어, 그 문장의 말투를 유지하게 가르친다.
"""
import json
import re

from .jobs import Job
from .langs import lang_name
from . import engine, lexicon

BATCH = 12

_JA_POLITE = ("です", "ます", "ません", "ました", "ましょう", "ください", "下さい", "でしょう", "ございます", "でした", "ですか", "なさい")
_JA_CASUAL = ("だよ", "だね", "だろ", "じゃん", "じゃない", "かな", "もん", "てる", "てた", "んだ", "ごめん")
_KO_POLITE_END = re.compile(r"(습니다|습니까|세요|십시오|입니다|예요|이에요|해요|죠|요|니다|까요)$")
_KO_CASUAL_END = re.compile(r"(야|냐|지|어|아|다|군|네|해|줘|래|려|걸|까)$")
_PUNCT = re.compile(r"[\s？?！!。.…~〜、,・]+")
_EN_POLITE = ("please", "could you", "would you", "thank you", "thanks for")
_EN_CASUAL = ("gonna", "wanna", "hey", "yeah", "yep")

KO_SPEECH_LESSON = """You translate into Korean and you must keep the speaker's speech level.
Each item includes "speech":
- polite = 존댓말 only. Use 해요체 or 하십시오체 (요, 세요, 습니다, ㅂ니다). Never use 반말.
- casual = 반말 only. Use 해체 (어, 아, 야, 지, 다). Never add 요 or 습니다.
- unknown = infer the level from that sentence and keep one level for the whole item.
Never mix 존댓말 and 반말 in one item. Do not make casual speech polite, or polite speech casual.
Examples:
- polite: 遅れてすみません → 늦어서 죄송합니다
- casual: 遅れた、ごめん → 늦었어, 미안
- polite: Please wait a moment → 잠깐만 기다려 주세요
- casual: Wait → 잠깐만 기다려
- polite: こんなプレイしか思いつきません → 이런 플레이밖에 생각나지 않아요
- casual: すごいよ → 대단해
- おかえり → 어서 와. おめでとう → 축하해 (존댓말이면 축하해요).
- レム → 렘. Never 레무.
- プレイ is the loanword 플레이, not 놀이.
- 遅くなってすみません → 늦어서 죄송합니다, not 멀리.
- Translate only what is written. Do not expand a fragment into a different sentence.
- Leave a line that is only a number unchanged.
"""


def normalize_ocr_line(line: str) -> str:
    """인식이 자주 깨뜨리는 형태만 고친다. 문장 뜻은 바꾸지 않는다."""
    line = re.sub(r"[ \t]+", " ", line).strip()
    line = re.sub(r"(?i)\bdeshita\b", "でした", line)
    line = re.sub(r"(?i)\bkudasai\b", "ください", line)
    line = re.sub(r"(?i)\bdesu\b", "です", line)
    line = re.sub(r"くださ\s*い|くでさい|くだい", "ください", line)
    if re.search(r"すみません|ごめん", line):
        line = line.replace("遥くなっ", "遅くなっ")
    line = re.sub(r"[:：;；]*A[:：;；,、]*", "", line)
    line = line.replace("老への", "君への")
    return line.strip()


def _compact(text: str) -> str:
    return _PUNCT.sub("", text)


def speech_level(text: str, source: str) -> str:
    """문장의 말투. polite(존댓말) | casual(반말) | unknown."""
    compact = _compact(text)
    if source == "ja" or (_has_kana(text) and not _has_hangul(text)):
        if any(mark in text for mark in _JA_POLITE):
            return "polite"
        if "ごめん" in text and "なさい" not in text and "すみません" not in text:
            return "casual"
        if any(mark in text for mark in _JA_CASUAL):
            return "casual"
        if re.search(r"[よねわぞぜ][\u30a0-\u30ff]", text):
            return "casual"
        if re.search(r"(た|る|だ|ない|て|ろ|よ|ね|の|わ|ぞ|ぜ|な|か)$", compact):
            return "casual"
        return "unknown"
    if source == "ko" or _has_hangul(text):
        if _KO_POLITE_END.search(compact):
            return "polite"
        if _KO_CASUAL_END.search(compact):
            return "casual"
        return "unknown"
    lowered = text.lower()
    if any(mark in lowered for mark in _EN_POLITE):
        return "polite"
    if any(mark in lowered for mark in _EN_CASUAL):
        return "casual"
    return "unknown"


def _has_kana(text: str) -> bool:
    return bool(re.search(r"[\u3040-\u30ff]", text))


def _has_hangul(text: str) -> bool:
    return bool(re.search(r"[\uac00-\ud7a3]", text))


def is_number_only(text: str) -> bool:
    return bool(re.fullmatch(r"[\d０-９]+", _compact(text)))


def korean_level(text: str) -> str:
    """번역문이 존댓말인지 반말인지. 한글이 없으면 unknown."""
    if not _has_hangul(text):
        return "unknown"
    return speech_level(text, "ko")


def _swap_ending(text: str, level: str) -> str:
    match = re.search(r"[\s.!?~…。！？]+$", text)
    tail = match.group(0) if match else ""
    body = text[: match.start()] if match else text
    pairs = (
        [("줘", "주세요"), ("않아", "않아요"), ("없어", "없어요"), ("거야", "거예요"), ("이야", "이에요"), ("야", "예요"), ("해", "해요"), ("려", "려요"), ("어", "어요"), ("아", "아요"), ("다", "습니다")]
        if level == "polite"
        else [("했습니다", "했다"), ("였습니다", "였다"), ("었습니다", "었다"), ("았습니다", "았다"), ("주세요", "줘"), ("에요", "야"), ("이에요", "이야"), ("예요", "야"), ("해요", "해"), ("어요", "어"), ("아요", "아")]
    )
    for old, new in pairs:
        if body.endswith(old):
            return body[: -len(old)] + new + tail
    return text


def align_korean_level(text: str, level: str) -> str:
    """모델이 말투를 놓치면 끝 어미만 존댓말·반말에 맞춘다."""
    if level not in ("polite", "casual") or korean_level(text) in (level, "unknown"):
        return text
    fixed = _swap_ending(text, level)
    return fixed if korean_level(fixed) == level else text


def _apply_names(source: str, translated: str) -> str:
    if "レム" in source:
        translated = translated.replace("레무", "렘")
    return translated


def _items(texts: list[str], source: str, target: str) -> list:
    if target != "ko":
        return texts
    return [{"text": text, "speech": speech_level(text, source)} for text in texts]


def _lesson(target: str) -> str | None:
    if target == "ko":
        return KO_SPEECH_LESSON
    return "Match the source formality. Do not make a casual line formal, or a formal line casual."


async def translate_texts(job: Job, texts: list[str], source: str, target: str) -> list[str]:
    """순서와 개수를 유지해 번역하고, 어색하거나 원문과 어긋난 표현을 문장 단위로 고친다."""
    prepared = [normalize_ocr_line(text) for text in texts]
    _attach_lexicon(job, prepared, source, target)
    out: list[str] = []
    for i in range(0, len(prepared), BATCH):
        chunk = prepared[i : i + BATCH]
        usable = [(n, text) for n, text in enumerate(chunk) if text and not is_number_only(text)]
        translated = list(chunk)
        if usable:
            sources = [text for _, text in usable]
            job.set_stage("translate", "번역 중")
            drafts = await _translate_batch(job, sources, source, target)
            polish = "존댓말·반말을 맞추는 중" if target == "ko" else "번역을 문장에 맞게 다듬는 중"
            job.set_stage("translate", polish)
            revised = await _revise_batch(job, sources, drafts, source, target)
            for (n, src), line in zip(usable, revised):
                translated[n] = await _match_level(job, src, line, source, target)
        out += translated
    return out


def _attach_lexicon(job: Job, texts: list[str], source: str, target: str):
    """웹에서 배운 표현 중 이 문장들에 나오는 것만 번역 지시에 붙인다 (읽기만 함)."""
    hits = lexicon.lookup(texts, source, target)
    job.lexicon_hint = lexicon.hint_text(hits)
    job.lexicon_used = max(job.lexicon_used, len(hits))


async def _translate_batch(job: Job, texts: list[str], source: str, target: str) -> list[str]:
    if not texts:
        return []
    src, tgt = lang_name(source), lang_name(target)
    prompt = (
        f"Translate each item from {src} into natural {tgt}.\n"
        "Translate the meaning of the whole sentence, not word-by-word when that sounds unnatural.\n"
        "Keep names, numbers and line breaks. Do not add explanations.\n"
        f"Keep the same order and exactly {len(texts)} items.\n"
        'Return JSON only: {"translations": ["..."]}\n'
        f"Items: {json.dumps(_items(texts, source, target), ensure_ascii=False)}"
    )
    data = await engine.chat_json(job, prompt, system=_lesson(target), role="translator")
    tr = data.get("translations")
    if isinstance(tr, list) and len(tr) == len(texts) and all(isinstance(t, str) for t in tr):
        return tr

    result = []
    for text in texts:
        level = speech_level(text, source) if target == "ko" else "unknown"
        one = await engine.chat_json(
            job,
            f"Translate the following text from {src} into natural {tgt}.\n"
            + (f"speech={level}. Follow the speech-level rules.\n" if target == "ko" else "")
            + "Translate the sentence as a whole. Do not add explanations.\n"
            'Return JSON only: {"translation": "..."}\n'
            f"Text: {json.dumps(text, ensure_ascii=False)}",
            system=_lesson(target),
            role="translator",
        )
        result.append(str(one.get("translation") or text))
    return result


async def _revise_batch(job: Job, sources: list[str], drafts: list[str], source: str, target: str) -> list[str]:
    """초벌 번역을 원문과 비교해, 뜻이 어긋나거나 말투가 다른 곳을 고친다."""
    if not sources:
        return []
    src, tgt = lang_name(source), lang_name(target)
    if target == "ko":
        pairs = [
            {"source": s, "speech": speech_level(s, source), "draft": d}
            for s, d in zip(sources, drafts)
        ]
        speech_rule = (
            "- If speech is polite, the Korean must be 존댓말 only. If it is casual, 반말 only. "
            "Rewrite the draft when the speech level does not match.\n"
        )
    else:
        pairs = [{"source": s, "draft": d} for s, d in zip(sources, drafts)]
        speech_rule = "- Match the source formality.\n"
    prompt = (
        f"Revise these {tgt} drafts so each one matches its {src} source.\n"
        "For every pair:\n"
        "- Fix words that do not mean what the source says.\n"
        "- Rewrite awkward phrasing so it reads as a natural sentence in the target language.\n"
        + speech_rule
        + "- If a source word is an obvious typo or recognition glitch, infer the intended word from that sentence only.\n"
        "- Do not add facts, names, feelings, or explanations that the source does not support.\n"
        "- Keep line breaks inside an item.\n"
        f"Keep the same order and exactly {len(sources)} items.\n"
        'Return JSON only: {"translations": ["..."]}\n'
        f"Pairs: {json.dumps(pairs, ensure_ascii=False)}"
    )
    data = await engine.chat_json(job, prompt, system=_lesson(target), role="translator")
    revised = data.get("translations")
    if not (isinstance(revised, list) and len(revised) == len(drafts) and all(isinstance(t, str) for t in revised)):
        return [_apply_names(src, draft) for src, draft in zip(sources, drafts)]
    return [_apply_names(src, item.strip() or draft) for src, draft, item in zip(sources, drafts, revised)]


async def _match_level(job: Job, source_text: str, translated: str, source: str, target: str) -> str:
    """말투가 원문과 다르면 그 줄만 다시 번역하고, 그래도 다르면 어미를 고친다."""
    if target != "ko":
        return translated
    level = speech_level(source_text, source)
    if level == "unknown" or korean_level(translated) in (level, "unknown"):
        return translated
    src, tgt = lang_name(source), lang_name(target)
    one = await engine.chat_json(
        job,
        f"Translate from {src} into {tgt}. speech={level}.\n"
        "The previous translation used the wrong Korean speech level.\n"
        "polite must end in 존댓말 (요, 세요, 습니다). casual must end in 반말 and must not end in 요 or 습니다.\n"
        "Do not add words that are not in the source.\n"
        'Return JSON only: {"translation": "..."}\n'
        f"Text: {json.dumps(source_text, ensure_ascii=False)}",
        system=_lesson(target),
        role="translator",
    )
    retried = _apply_names(source_text, str(one.get("translation") or translated).strip() or translated)
    if korean_level(retried) in (level, "unknown"):
        return retried
    return align_korean_level(retried, level)
