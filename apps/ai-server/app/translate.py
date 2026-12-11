"""로컬 LLM으로 텍스트 목록을 번역한 뒤, 목표 언어의 말투에 맞게 한 번 다듬는다.

언어별 말투는 모델 가중치를 바꾸지 않는다. 글자 인식·음성 인식과 같은 모델을 쓰기 때문이다.
번역 호출마다 그 언어의 말투 규칙을 붙인다.
"""
import json
import re

from .jobs import Job
from .langs import lang_name
from .lang_style import lesson, output_level, speech_level
from . import engine, lexicon

BATCH = 12


def normalize_ocr_line(line: str) -> str:
    """줄 안의 공백만 정리한다. 특정 단어는 바꾸지 않는다."""
    return re.sub(r"[ \t]+", " ", line).strip()


def is_number_only(text: str) -> bool:
    compact = re.sub(r"[\s.。,、]+", "", text)
    return bool(re.fullmatch(r"[\d０-９]+", compact))


def korean_level(text: str) -> str:
    """번역문이 존댓말인지 반말인지."""
    return output_level(text, "ko")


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


def _items(texts: list[str], source: str) -> list:
    return [{"text": text, "speech": speech_level(text, source)} for text in texts]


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
            job.set_stage("translate", "단어 뜻을 맞추는 중")
            drafts = await _translate_batch(job, sources, source, target)
            job.set_stage("translate", "문장을 다듬는 중")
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
        f"Choose the standard {tgt} equivalent of each word and term in these {src} items.\n"
        "Accuracy of terms comes first. Do not paraphrase a term into a vague synonym.\n"
        "Then join those terms into one sentence. Keep names, numbers, units, and line breaks.\n"
        f"Keep the same order and exactly {len(texts)} items.\n"
        'Return JSON only: {"translations": ["..."]}\n'
        f"Items: {json.dumps(_items(texts, source), ensure_ascii=False)}"
    )
    data = await engine.chat_json(job, prompt, system=lesson(source, target), role="translator")
    tr = data.get("translations")
    if isinstance(tr, list) and len(tr) == len(texts) and all(isinstance(t, str) for t in tr):
        return tr

    result = []
    for text in texts:
        level = speech_level(text, source)
        one = await engine.chat_json(
            job,
            f"Translate the following text from {src} into natural {tgt}.\n"
            f"speech={level}. Follow the speech-level rules for {tgt}.\n"
            "Translate the sentence as a whole. Do not add explanations.\n"
            'Return JSON only: {"translation": "..."}\n'
            f"Text: {json.dumps(text, ensure_ascii=False)}",
            system=lesson(source, target),
            role="translator",
        )
        result.append(str(one.get("translation") or text))
    return result


async def _revise_batch(job: Job, sources: list[str], drafts: list[str], source: str, target: str) -> list[str]:
    """초벌 번역을 원문과 비교해, 뜻이 어긋나거나 말투가 다른 곳을 고친다."""
    if not sources:
        return []
    src, tgt = lang_name(source), lang_name(target)
    pairs = [
        {"source": s, "speech": speech_level(s, source), "draft": d}
        for s, d in zip(sources, drafts)
    ]
    speech_rule = "- Rewrite the draft when its speech level does not match the source speech field.\n"
    prompt = (
        f"Rewrite each {tgt} draft of a {src} line so it sounds like a natural sentence, while keeping its terms.\n"
        "For every pair:\n"
        "- Keep the draft's names, numbers, and content words unless a word does not mean the source.\n"
        "- Change only word order, particles, and endings so a native speaker would say it that way.\n"
        + speech_rule
        + "- If a source word is an obvious recognition glitch, infer the intended word from that sentence only.\n"
        "- Do not add facts or drop a content word.\n"
        "- Keep line breaks inside an item.\n"
        f"Keep the same order and exactly {len(sources)} items.\n"
        'Return JSON only: {"translations": ["..."]}\n'
        f"Pairs: {json.dumps(pairs, ensure_ascii=False)}"
    )
    data = await engine.chat_json(job, prompt, system=lesson(source, target), role="translator")
    revised = data.get("translations")
    if not (isinstance(revised, list) and len(revised) == len(drafts) and all(isinstance(t, str) for t in revised)):
        return list(drafts)
    return [item.strip() or draft for draft, item in zip(drafts, revised)]


async def _match_level(job: Job, source_text: str, translated: str, source: str, target: str) -> str:
    """말투가 원문과 다르면 그 줄만 다시 번역하고, 그래도 다르면 어미를 고친다."""
    level = speech_level(source_text, source)
    if level == "unknown" or output_level(translated, target) in (level, "unknown"):
        return translated
    src, tgt = lang_name(source), lang_name(target)
    one = await engine.chat_json(
        job,
        f"Translate from {src} into {tgt}. speech={level}.\n"
        "The previous translation used the wrong politeness for the target language.\n"
        "Follow the target language's polite or casual system. Do not add words that are not in the source.\n"
        'Return JSON only: {"translation": "..."}\n'
        f"Text: {json.dumps(source_text, ensure_ascii=False)}",
        system=lesson(source, target),
        role="translator",
    )
    retried = str(one.get("translation") or translated).strip() or translated
    if output_level(retried, target) in (level, "unknown"):
        return retried
    if target == "ko":
        return align_korean_level(retried, level)
    return retried
