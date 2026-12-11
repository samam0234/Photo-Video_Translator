"""웹 언어 학습 작업 — 허용 사이트를 읽고, 그 언어에서 실제로 쓰이는 표현을 용어집에 쌓는다.

흐름 (작업 종류 "learn", 번역 작업과 같은 대기열에서 하나씩 실행):
1. 시작 주소(없으면 도메인 첫 페이지)부터 같은 허용 사이트 안의 링크를 따라 최대 N 페이지
2. 페이지마다 본문 일부(최대 3500자)를 LLM 에 보내 관용구·구어·용어와 자연스러운 번역을 뽑는다
3. 뽑은 표현이 실제로 그 페이지에 있는지 확인한다(지어낸 표현 제거)
4. 한 번 더 예문 속 뜻과 번역이 맞는지 확인해 틀리면 고치거나 버린다
5. 읽기 표시(후리가나)를 빼고 용어집(lexicon.py)에 저장

페이지 원문은 저장하지 않는다. 사용자 업로드 데이터는 이 작업에 쓰지 않는다.
"""
import json
import re
from collections import deque
from urllib.parse import urlsplit

from . import engine, lexicon
from .crawler import FetchError, SafeFetcher, clean_url, host_allowed
from .jobs import Job
from .langs import lang_name

MAX_PAGES = 30
EXCERPT_CHARS = 3500
MAX_ITEMS_PER_PAGE = 15


def _excerpt(text: str) -> str:
    """문장이 있는 줄을 우선해 앞에서부터 잘라 쓴다 (메뉴·짧은 조각 제외)."""
    lines = [line for line in text.split("\n") if len(line) >= 12]
    out, size = [], 0
    for line in lines:
        if size + len(line) > EXCERPT_CHARS:
            break
        out.append(line)
        size += len(line) + 1
    return "\n".join(out)


def _clip(value, n: int) -> str:
    return str(value or "").strip()[:n]


def _valid_items(raw, page_text: str) -> list[dict]:
    if not isinstance(raw, list):
        return []
    haystack = page_text.casefold()
    items, terms = [], set()
    for it in raw[:MAX_ITEMS_PER_PAGE]:
        if not isinstance(it, dict):
            continue
        term = _clip(it.get("term"), 80)
        translation = _clip(it.get("translation"), 120)
        if len(term) < 2 or not translation or term.casefold() in terms:
            continue
        if term.casefold() not in haystack:  # 페이지에 없는 표현은 버린다
            continue
        kind = it.get("kind") if it.get("kind") in lexicon.KINDS else "phrase"
        example = _clip(it.get("example"), 120)
        if example and example.casefold() not in haystack:
            example = ""
        terms.add(term.casefold())
        items.append({"term": term, "translation": translation, "kind": kind, "note": _clip(it.get("note"), 160), "example": example})
    return items


async def _extract(job: Job, text: str, source: str, target: str) -> list[dict]:
    src, tgt = lang_name(source), lang_name(target)
    prompt = (
        f"Below is text from a {src} web page. Study how {src} is actually used here.\n"
        f"Pick up to {MAX_ITEMS_PER_PAGE} words or expressions from the text that a translator from {src} into {tgt} should learn:\n"
        "idioms, colloquial phrases, slang, set phrases, domain terms, loanwords, and proper names with a standard rendering.\n"
        "Skip ordinary words that any dictionary translates the same way.\n"
        "For each item:\n"
        '- "term": copied exactly as it appears in the text\n'
        f'- "translation": the natural {tgt} rendering a native speaker would use (not word-by-word)\n'
        '- "kind": one of idiom, slang, phrase, term, name\n'
        f'- "note": a short usage note in {tgt} (register, nuance, when it is used)\n'
        '- "example": one short sentence copied from the text that uses the term (max 120 characters)\n'
        'Return JSON only: {"items": [ ... ]}. Return {"items": []} if the text is not written in '
        f"{src}.\n\nText:\n{text}"
    )
    data = await engine.chat_json(job, prompt, role="translator")
    return data.get("items") if isinstance(data, dict) else []


_RUBY = re.compile(r"[（(][\u3041-\u3096\u30fc]+[)）]")


def _strip_ruby(term: str) -> str:
    """'工面（くめん）' → '工面'. 일반 문장에는 읽기 표시가 없으므로 저장할 때 뺀다."""
    return _RUBY.sub("", term).strip() or term


async def _verify(job: Job, items: list[dict], source: str, target: str) -> list[dict]:
    """두 번째 확인: 예문 속 뜻과 번역이 맞는지 다시 보고, 틀리면 고치거나 버린다."""
    if not items:
        return []
    src, tgt = lang_name(source), lang_name(target)
    payload = [{"i": n, "term": it["term"], "translation": it["translation"], "example": it["example"]} for n, it in enumerate(items)]
    prompt = (
        f"Check each {src} term and its proposed {tgt} translation, using the example sentence for context.\n"
        "For each item decide:\n"
        '- "ok": true if the translation is the correct meaning in that context\n'
        f'- "fixed": if it is wrong but you are sure of the correct {tgt} rendering, give it; otherwise empty\n'
        "Be strict. A wrong glossary entry harms future translations more than a missing one.\n"
        'Return JSON only: {"checks": [{"i": 0, "ok": true, "fixed": ""}]}\n'
        f"Items: {json.dumps(payload, ensure_ascii=False)}"
    )
    data = await engine.chat_json(job, prompt, role="translator")
    checks = data.get("checks") if isinstance(data, dict) else None
    if not isinstance(checks, list):
        return []  # 확인하지 못한 표현은 저장하지 않는다
    kept = []
    for c in checks:
        if not isinstance(c, dict) or not isinstance(c.get("i"), int) or not 0 <= c["i"] < len(items):
            continue
        it = dict(items[c["i"]])
        fixed = _clip(c.get("fixed"), 120)
        if c.get("ok") is True:
            kept.append(it)
        elif fixed and fixed != it["translation"]:
            it["translation"] = fixed
            kept.append(it)
    return kept


async def learn_pipeline(job: Job):
    params = json.loads(job.input_path.read_text(encoding="utf-8"))
    domain: str = params["domain"]
    source, target = params["sourceLang"], params["targetLang"]
    max_pages = max(1, min(int(params.get("maxPages") or 5), MAX_PAGES))
    if domain not in lexicon.allowed_domains():
        raise RuntimeError(f"허용 목록에 없는 사이트입니다: {domain}")

    # 시작 주소가 없으면 도메인 첫 페이지 (www 없이 등록되므로 www 주소도 함께 시도)
    seeds = [clean_url(u) for u in params.get("seeds") or []] or [f"https://{domain}/", f"https://www.{domain}/"]
    queue: deque[str] = deque(u for u in seeds if host_allowed(urlsplit(u).hostname, [domain]))
    if not queue:
        raise RuntimeError("시작 주소가 선택한 사이트에 속하지 않습니다.")
    visited: set[str] = set()
    read = 0  # 실제로 읽은 페이지 수 (최대 페이지 수는 이것으로 센다)
    pages: list[dict] = []
    learned = 0
    samples: list[dict] = []

    fetcher = SafeFetcher([domain])
    try:
        # 실패한 주소는 페이지 수에 넣지 않되, 시도 횟수는 최대 페이지의 3배로 묶는다
        while queue and read < max_pages and len(visited) < max_pages * 3:
            url = queue.popleft()
            if url in visited:
                continue
            visited.add(url)
            job.set_stage("crawl", f"페이지 읽는 중: {urlsplit(url).path or '/'}", read + 1, max_pages)
            try:
                page = await fetcher.fetch(url)
            except FetchError as exc:
                pages.append({"url": url, "status": "skipped", "reason": str(exc), "learned": 0})
                continue
            read += 1
            if page.url != url:
                visited.add(page.url)

            for link in page.links:  # 같은 사이트 안 링크만 이어서 읽는다
                if link not in visited and link not in queue and host_allowed(urlsplit(link).hostname, [domain]):
                    queue.append(link)

            if source != "auto" and page.lang and page.lang != source:
                pages.append({"url": page.url, "status": "skipped", "reason": f"페이지 언어가 다릅니다 ({page.lang})", "learned": 0})
                continue
            text = _excerpt(page.text)
            if len(text) < 80:
                pages.append({"url": page.url, "status": "skipped", "reason": "읽을 본문이 거의 없습니다", "learned": 0})
                continue

            page_source = source if source != "auto" else (page.lang or "auto")
            job.set_stage("learn", f"표현 배우는 중: {page.title or urlsplit(page.url).path}", read, max_pages)
            items = _valid_items(await _extract(job, text, page_source, target), text)
            job.set_stage("verify", f"배운 표현 확인 중 ({len(items)}개)", read, max_pages)
            items = await _verify(job, items, page_source, target)
            for it in items:
                it["term"] = _strip_ruby(it["term"])
            added = lexicon.add_entries(page_source, target, items, page.url, domain)
            learned += added
            samples += items[: max(0, 20 - len(samples))]
            pages.append({"url": page.url, "title": page.title, "status": "learned", "learned": added, "found": len(items)})
    finally:
        await fetcher.close()

    job.result = {
        "kind": "learn",
        "domain": domain,
        "sourceLang": source,
        "targetLang": target,
        "pagesVisited": read,
        "learned": learned,
        "pages": pages,
        "samples": samples,
    }
    if not any(p["status"] == "learned" for p in pages):
        reasons = "; ".join(sorted({p.get("reason", "") for p in pages if p.get("reason")}))[:300]
        raise RuntimeError(f"읽을 수 있는 페이지가 없었습니다. {reasons}")
