"""Theme preference definitions and validation helpers for CertiChain."""

DEFAULT_THEME = "system"
SUPPORTED_THEME_CODES: tuple[str, ...] = ("light", "dark", "system")


def is_supported_theme(value: str | None) -> bool:
    if not value:
        return False
    return str(value).strip().lower() in SUPPORTED_THEME_CODES


def normalize_theme_mode(value: str | None, fallback: str = DEFAULT_THEME) -> str:
    if not value:
        return fallback
    cleaned = str(value).strip().lower()
    return cleaned if cleaned in SUPPORTED_THEME_CODES else fallback
