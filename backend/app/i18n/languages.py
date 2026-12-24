"""Registry of supported offline CertiChain UI and receipt languages."""

from typing import TypedDict


class LanguageMeta(TypedDict):
    code: str
    name: str
    native_name: str
    dir: str
    intl_locale: str
    pdf_font_family: str


DEFAULT_LANGUAGE = "en"

SUPPORTED_LANGUAGES: list[LanguageMeta] = [
    {
        "code": "en",
        "name": "English",
        "native_name": "English",
        "dir": "ltr",
        "intl_locale": "en-US",
        "pdf_font_family": "Noto Sans",
    },
    {
        "code": "hi",
        "name": "Hindi",
        "native_name": "हिन्दी",
        "dir": "ltr",
        "intl_locale": "hi-IN",
        "pdf_font_family": "Noto Sans Devanagari",
    },
    {
        "code": "te",
        "name": "Telugu",
        "native_name": "తెలుగు",
        "dir": "ltr",
        "intl_locale": "te-IN",
        "pdf_font_family": "Noto Sans Telugu",
    },
    {
        "code": "ta",
        "name": "Tamil",
        "native_name": "தமிழ்",
        "dir": "ltr",
        "intl_locale": "ta-IN",
        "pdf_font_family": "Noto Sans Tamil",
    },
    {
        "code": "kn",
        "name": "Kannada",
        "native_name": "ಕನ್ನಡ",
        "dir": "ltr",
        "intl_locale": "kn-IN",
        "pdf_font_family": "Noto Sans Kannada",
    },
    {
        "code": "ml",
        "name": "Malayalam",
        "native_name": "മലയാളം",
        "dir": "ltr",
        "intl_locale": "ml-IN",
        "pdf_font_family": "Noto Sans Malayalam",
    },
    {
        "code": "mr",
        "name": "Marathi",
        "native_name": "मराठी",
        "dir": "ltr",
        "intl_locale": "mr-IN",
        "pdf_font_family": "Noto Sans Devanagari",
    },
    {
        "code": "bn",
        "name": "Bengali",
        "native_name": "বাংলা",
        "dir": "ltr",
        "intl_locale": "bn-IN",
        "pdf_font_family": "Noto Sans Bengali",
    },
    {
        "code": "gu",
        "name": "Gujarati",
        "native_name": "ગુજરાતી",
        "dir": "ltr",
        "intl_locale": "gu-IN",
        "pdf_font_family": "Noto Sans Gujarati",
    },
    {
        "code": "ur",
        "name": "Urdu",
        "native_name": "اردو",
        "dir": "rtl",
        "intl_locale": "ur-PK",
        "pdf_font_family": "Noto Sans Arabic",
    },
]

_LANG_BY_CODE: dict[str, LanguageMeta] = {item["code"]: item for item in SUPPORTED_LANGUAGES}
SUPPORTED_LANGUAGE_CODES: tuple[str, ...] = tuple(_LANG_BY_CODE.keys())


def is_supported_language(code: str | None) -> bool:
    if not code:
        return False
    base = str(code).strip().lower().replace("_", "-").split("-", 1)[0]
    return base in _LANG_BY_CODE


def normalize_language_code(code: str | None, fallback: str = DEFAULT_LANGUAGE) -> str:
    if not code:
        return fallback
    raw = str(code).strip().lower().replace("_", "-")
    if not raw or len(raw) > 24:
        return fallback
    base = raw.split("-", 1)[0]
    return base if base in _LANG_BY_CODE else fallback


def get_language_meta(code: str | None) -> LanguageMeta:
    norm = normalize_language_code(code)
    return _LANG_BY_CODE[norm]
