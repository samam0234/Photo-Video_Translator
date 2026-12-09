"""언어 이름(프롬프트용)과 언어별 폰트."""
from pathlib import Path

from .config import settings

LANG_NAMES = {
    "auto": "the original language",
    "ko": "Korean",
    "en": "English",
    "ja": "Japanese",
    "zh": "Simplified Chinese",
    "es": "Spanish",
    "fr": "French",
    "de": "German",
    "vi": "Vietnamese",
    "th": "Thai",
}

# 언어 코드 → (폰트 파일, 폰트 패밀리 이름)
_FONTS = {
    "ko": ("malgun.ttf", "Malgun Gothic"),
    "ja": ("YuGothM.ttc", "Yu Gothic Medium"),
    "zh": ("msyh.ttc", "Microsoft YaHei"),
    "th": ("LeelawUI.ttf", "Leelawadee UI"),
}
_DEFAULT_FONT = ("arial.ttf", "Arial")
_FALLBACK_FONT = ("malgun.ttf", "Malgun Gothic")


def lang_name(code: str) -> str:
    return LANG_NAMES.get(code, code)


def font_for(lang: str) -> tuple[Path, str]:
    """번역 언어를 표시할 수 있는 폰트 (파일 경로, 패밀리 이름)."""
    for file, family in (_FONTS.get(lang, _DEFAULT_FONT), _FALLBACK_FONT):
        path = settings.fonts_dir / file
        if path.exists():
            return path, family
    raise FileNotFoundError(f"폰트를 찾을 수 없습니다: {settings.fonts_dir}")
