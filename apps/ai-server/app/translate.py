"""로컬 LLM(gemma4:e4b)으로 텍스트 목록을 번역한 뒤, 원문에 맞게 한 번 다듬는다.

존댓말·반말은 모델 가중치를 다시 학습하지 않는다. 글자 인식·음성 인식과 같은 모델을 쓰기 때문이다.
대신 번역 호출마다 말투 판별과 예시(시스템 지시)를 넣어, 그 문장의 말투를 유지하게 가르친다.
"""
import json
import re

from .jobs import Job
from .langs import lang_name
from . import engine

BATCH = 12

_JA_POLITE = ("です", "ます", "ません", "ました", "ましょう", "ください", "下さい", "でしょう", "ございます", "でした", "ですか", "なさい")
_JA_CASUAL = ("だよ", "だね", "だろ", "じゃん", "じゃない", "かな", "もん", "てる", "てた", "んだ", "ごめん")
_KO_POLITE_END = re.compile(r"(습니다|습니까|세요|십시오|입니다|예요|이에요|해요|죠|요|니다)$")
_KO_CASUAL_END = re.compile(r"(야|냐|지|어|아|다|군|네)$")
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
"""


def speech_level(text: str, source: str) -> str:
    """문장의 말투. polite(존댓말) | casual(반말) | unknown."""
    compact = re.sub(r"\s+", "", text)
    if source == "ja" or (_has_kana(text) and not _has_hangul(text)):
        if any(mark in text for mark in _JA_POLITE):
            return "polite"
        if "ごめん" in text and "なさい" not in text and "すみません" not in text:
            return "casual"
        if any(mark in text for mark in _JA_CASUAL):
            return "casual"
        if re.search(r"(た|る|だ|ない|て|ろ|よ|ね)$", compact):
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
    out: list[str] = []
    for i in range(0, len(texts), BATCH):
        chunk = texts[i : i + BATCH]
        job.set_stage("translate", "번역 중")
        drafts = await _translate_batch(job, chunk, source, target)
        polish = "존댓말·반말을 맞추는 중" if target == "ko" else "번역을 문장에 맞게 다듬는 중"
        job.set_stage("translate", polish)
        out += await _revise_batch(job, chunk, drafts, source, target)
    return out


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
        return drafts
    return [item.strip() or draft for item, draft in zip(revised, drafts)]
