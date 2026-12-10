"""로컬 LLM(gemma4:e4b)으로 텍스트 목록을 번역한 뒤, 원문에 맞게 한 번 다듬는다."""
import json

from .jobs import Job
from .langs import lang_name
from . import engine

BATCH = 12


async def translate_texts(job: Job, texts: list[str], source: str, target: str) -> list[str]:
    """순서와 개수를 유지해 번역하고, 어색하거나 원문과 어긋난 표현을 문장 단위로 고친다."""
    out: list[str] = []
    for i in range(0, len(texts), BATCH):
        chunk = texts[i : i + BATCH]
        job.set_stage("translate", "번역 중")
        drafts = await _translate_batch(job, chunk, source, target)
        job.set_stage("translate", "번역을 문장에 맞게 다듬는 중")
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
        f"Items: {json.dumps(texts, ensure_ascii=False)}"
    )
    data = await engine.chat_json(job, prompt, role="translator")
    tr = data.get("translations")
    if isinstance(tr, list) and len(tr) == len(texts) and all(isinstance(t, str) for t in tr):
        return tr

    result = []
    for text in texts:
        one = await engine.chat_json(
            job,
            f"Translate the following text from {src} into natural {tgt}.\n"
            "Translate the sentence as a whole. Do not add explanations.\n"
            'Return JSON only: {"translation": "..."}\n'
            f"Text: {json.dumps(text, ensure_ascii=False)}",
            role="translator",
        )
        result.append(str(one.get("translation") or text))
    return result


async def _revise_batch(job: Job, sources: list[str], drafts: list[str], source: str, target: str) -> list[str]:
    """초벌 번역을 원문과 비교해, 뜻이 어긋나거나 어색한 곳만 자연스럽게 고친다."""
    if not sources:
        return []
    src, tgt = lang_name(source), lang_name(target)
    pairs = [{"source": s, "draft": d} for s, d in zip(sources, drafts)]
    prompt = (
        f"Revise these {tgt} drafts so each one matches its {src} source.\n"
        "For every pair:\n"
        "- Fix words that do not mean what the source says.\n"
        "- Rewrite awkward phrasing so it reads as a natural sentence in the target language.\n"
        "- If a source word is an obvious typo or recognition glitch, infer the intended word from that sentence only.\n"
        "- Do not add facts, names, feelings, or explanations that the source does not support.\n"
        "- Keep line breaks inside an item.\n"
        f"Keep the same order and exactly {len(sources)} items.\n"
        'Return JSON only: {"translations": ["..."]}\n'
        f"Pairs: {json.dumps(pairs, ensure_ascii=False)}"
    )
    data = await engine.chat_json(job, prompt, role="translator")
    revised = data.get("translations")
    if not (isinstance(revised, list) and len(revised) == len(drafts) and all(isinstance(t, str) for t in revised)):
        return drafts
    return [item.strip() or draft for item, draft in zip(revised, drafts)]
