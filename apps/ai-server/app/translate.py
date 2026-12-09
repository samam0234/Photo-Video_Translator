"""로컬 LLM(gemma4:e4b)으로 텍스트 목록을 번역한다."""
import json

from .jobs import Job
from .langs import lang_name
from .ollama_client import ollama

BATCH = 20


async def translate_texts(job: Job, texts: list[str], source: str, target: str) -> list[str]:
    """순서와 개수를 유지해 번역. 한 번에 받은 결과의 개수가 맞지 않으면 한 줄씩 다시 번역한다."""
    out: list[str] = []
    for i in range(0, len(texts), BATCH):
        out += await _translate_batch(job, texts[i : i + BATCH], source, target)
    return out


async def _translate_batch(job: Job, texts: list[str], source: str, target: str) -> list[str]:
    if not texts:
        return []
    src, tgt = lang_name(source), lang_name(target)
    prompt = (
        f"Translate each item of the JSON array from {src} into natural {tgt}.\n"
        f"Keep the same order and exactly {len(texts)} items. Keep numbers, proper nouns and line breaks.\n"
        'Return JSON only: {"translations": ["..."]}\n'
        f"Items: {json.dumps(texts, ensure_ascii=False)}"
    )
    data = await ollama.chat_json(prompt, on_token=job.add_token, on_notice=job.set_notice)
    tr = data.get("translations")
    if isinstance(tr, list) and len(tr) == len(texts) and all(isinstance(t, str) for t in tr):
        return tr

    result = []
    for text in texts:
        one = await ollama.chat_json(
            f"Translate the following text from {src} into natural {tgt}.\n"
            'Return JSON only: {"translation": "..."}\n'
            f"Text: {json.dumps(text, ensure_ascii=False)}",
            on_token=job.add_token, on_notice=job.set_notice,
        )
        result.append(str(one.get("translation", text)))
    return result
