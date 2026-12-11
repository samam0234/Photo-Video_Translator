"""언어별 말투 규칙.

특정 문장·이름을 외우지 않는다. 지원 언어마다 그 언어의 공손함/반말 체계만 가르친다.
"""
import re

_PUNCT = re.compile(r"[\s？?！!。.…~〜、,・]+")


def _compact(text: str) -> str:
    return _PUNCT.sub("", text)


def _has_kana(text: str) -> bool:
    return bool(re.search(r"[\u3040-\u30ff]", text))


def _has_hangul(text: str) -> bool:
    return bool(re.search(r"[\uac00-\ud7a3]", text))


def _has_thai(text: str) -> bool:
    return bool(re.search(r"[\u0e00-\u0e7f]", text))


def _has_han(text: str) -> bool:
    return bool(re.search(r"[\u4e00-\u9fff]", text))


_KO_POLITE = re.compile(r"(습니다|습니까|세요|십시오|입니다|예요|이에요|해요|죠|요|니다|까요)$")
_KO_CASUAL = re.compile(r"(야|냐|지|어|아|다|군|네|해|줘|래|려|걸|까)$")

_SOURCE_CUES = {
    "ko": "Korean: 요/습니다/세요 = polite. Plain 해체 endings (어/아/야/지) = casual.",
    "ja": "Japanese: です/ます/ください = polite. Plain forms, だ/よ/ね/の, ごめん without なさい = casual.",
    "en": "English: please, could you, would you = polite. gonna, wanna, hey = casual.",
    "zh": "Chinese: 您/请/请问 = polite. 你 without those = casual.",
    "es": "Spanish: usted = polite. tú/vos = casual.",
    "fr": "French: vous for one person = polite. tu = casual.",
    "de": "German: Sie = polite. du = casual.",
    "vi": "Vietnamese: ạ/dạ/xin/làm ơn = polite. mày/tao = casual.",
    "th": "Thai: ครับ/ค่ะ/คะ = polite. ว่ะ/เว้ย = casual.",
}

_TARGET_RULES = {
    "ko": "Korean: polite = 존댓말 only (해요체 or 하십시오체: 요, 세요, 습니다). casual = 반말 only (해체: 어, 아, 야, 지). Never mix them in one item.",
    "ja": "Japanese: polite = です/ます. casual = plain form. Do not add 尊敬語 or 謙譲語 unless the source itself is honorific.",
    "en": "English: polite = full forms and indirect requests. casual = contractions and direct wording. Do not add sir or madam.",
    "zh": "Chinese: polite = 您 and 请 where a request is made. casual = 你. Do not mix 您 and 你 in one item.",
    "es": "Spanish: polite = usted and its verb forms. casual = tú (or vos if the source uses vos). Do not mix usted and tú in one item.",
    "fr": "French: polite = vous for one person and its verb forms. casual = tu. Do not mix tu and vous in one item.",
    "de": "German: polite = Sie and its verb forms. casual = du. Do not mix Sie and du in one item.",
    "vi": "Vietnamese: polite = a consistent polite pronoun plus ạ when the source is polite. casual = no ạ, and a casual pronoun only if the source is casual. Do not invent a relationship.",
    "th": "Thai: polite = polite wording. Add ครับ or ค่ะ only when the source shows the speaker's gender. If gender is unknown, stay polite without guessing the particle. casual = no polite particle.",
}


def lesson(source: str, target: str) -> str:
    """번역 호출에 붙이는 언어별 기준. 단어는 표준 뜻, 문장은 그 언어의 말투."""
    src = _SOURCE_CUES.get(source, "Infer politeness from the source sentence itself.")
    tgt = _TARGET_RULES.get(target, _TARGET_RULES["en"])
    return (
        "Two standards, in this order:\n"
        "1. Words and terms: use the standard equivalent a dictionary or Google Translate would pick. "
        "Keep names, numbers, and units. Do not swap a correct term for a looser synonym. "
        "Repeat the same target term when the source repeats the same word.\n"
        "2. Sentences: after the terms are fixed, phrase the line the way a native speaker would say it. "
        "Use the target language's word order and particles. Do not leave source-language grammar in the sentence.\n"
        "Each item has speech: polite, casual, or unknown.\n"
        "If speech is unknown, choose one level and keep it for the whole item.\n"
        "Never mix two levels in one item.\n"
        "Do not add facts. Do not expand a fragment into a different sentence.\n"
        "Do not number the items, and do not leave the source word in parentheses. Return only the translation.\n"
        "Leave a line that is only a number unchanged.\n"
        f"How to read the source: {src}\n"
        f"How to write the target: {tgt}"
    )


def speech_level(text: str, source: str) -> str:
    """문장의 말투. polite | casual | unknown."""
    detected = source if source in _SOURCE_CUES else _script_lang(text)
    level = _DETECT.get(detected, _detect_en)(text)
    return level


def output_level(text: str, target: str) -> str:
    """번역문이 목표 언어의 어느 말투로 끝났는지."""
    if target not in _DETECT:
        return "unknown"
    return _DETECT[target](text)


def _script_lang(text: str) -> str:
    if _has_kana(text) and not _has_hangul(text):
        return "ja"
    if _has_hangul(text):
        return "ko"
    if _has_thai(text):
        return "th"
    if _has_han(text):
        return "zh"
    return "en"


def _detect_ko(text: str) -> str:
    compact = _compact(text)
    if _KO_POLITE.search(compact):
        return "polite"
    if _KO_CASUAL.search(compact):
        return "casual"
    return "unknown"


def _detect_ja(text: str) -> str:
    compact = _compact(text)
    if any(mark in text for mark in ("です", "ます", "ません", "ました", "ましょう", "ください", "下さい", "でしょう", "ございます", "でした", "ですか", "なさい")):
        return "polite"
    if "ごめん" in text and "なさい" not in text and "すみません" not in text:
        return "casual"
    if any(mark in text for mark in ("だよ", "だね", "だろ", "じゃん", "じゃない", "かな", "てる", "てた", "んだ")):
        return "casual"
    if re.search(r"[よねわぞぜ][\u30a0-\u30ff]", text):
        return "casual"
    if re.search(r"(た|る|だ|ない|て|ろ|よ|ね|の|わ|ぞ|ぜ|な|か)$", compact):
        return "casual"
    return "unknown"


def _detect_en(text: str) -> str:
    lowered = text.lower()
    if any(mark in lowered for mark in ("please", "could you", "would you", "thank you", "thanks for")):
        return "polite"
    if any(mark in lowered for mark in ("gonna", "wanna", "hey", "yeah", "yep")):
        return "casual"
    return "unknown"


def _detect_zh(text: str) -> str:
    if any(mark in text for mark in ("您", "请", "请问", "谢谢", "不好意思")):
        return "polite"
    if "你" in text:
        return "casual"
    return "unknown"


def _detect_es(text: str) -> str:
    lowered = text.lower()
    if re.search(r"\b(usted|ustedes)\b", lowered) or "por favor" in lowered:
        return "polite"
    if re.search(r"\b(tú|vos)\b", lowered):
        return "casual"
    return "unknown"


def _detect_fr(text: str) -> str:
    lowered = text.lower()
    has_tu = bool(re.search(r"\btu\b", lowered))
    has_vous = bool(re.search(r"\bvous\b", lowered))
    if has_tu and not has_vous:
        return "casual"
    if has_vous and not has_tu:
        return "polite"
    return "unknown"


def _detect_de(text: str) -> str:
    if re.search(r"\b(Sie|Ihnen|Ihr)\b", text):
        return "polite"
    if re.search(r"\b(du|dich|dir|dein)\b", text, re.I):
        return "casual"
    return "unknown"


def _detect_vi(text: str) -> str:
    lowered = text.lower()
    if any(mark in lowered for mark in ("ạ", "dạ", "xin ", "làm ơn")):
        return "polite"
    if any(mark in lowered for mark in ("mày", "tao")):
        return "casual"
    return "unknown"


def _detect_th(text: str) -> str:
    if any(mark in text for mark in ("ครับ", "ค่ะ", "คะ", "นะคะ")):
        return "polite"
    if any(mark in text for mark in ("ว่ะ", "เว้ย", "วะ")):
        return "casual"
    return "unknown"


_DETECT = {
    "ko": _detect_ko,
    "ja": _detect_ja,
    "en": _detect_en,
    "zh": _detect_zh,
    "es": _detect_es,
    "fr": _detect_fr,
    "de": _detect_de,
    "vi": _detect_vi,
    "th": _detect_th,
}
