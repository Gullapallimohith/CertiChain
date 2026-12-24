from fastapi import APIRouter

from app.i18n.languages import DEFAULT_LANGUAGE, SUPPORTED_LANGUAGES

router = APIRouter(prefix="/i18n", tags=["Internationalization"])


@router.get("/languages")
def list_supported_languages() -> dict:
    return {
        "default_language": DEFAULT_LANGUAGE,
        "supported_languages": SUPPORTED_LANGUAGES,
    }
