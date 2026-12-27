from pathlib import Path

from dotenv import load_dotenv
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]
DEFAULT_MODEL = "gemini-3.5-flash-lite"
DEFAULT_FALLBACK_MODEL = "gemini-3.1-flash-lite"

# The Google SDK reads its key from the process environment, not from Settings.
load_dotenv(BACKEND_DIR / ".env")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    gemini_api_key: str = ""
    gemini_model: str = DEFAULT_MODEL
    gemini_fallback_model: str = DEFAULT_FALLBACK_MODEL
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'data' / 'civicsignal.db').as_posix()}"
    media_dir: Path = BACKEND_DIR / "data" / "media"
    # One AI call. After this, the backup model gets one try.
    llm_call_timeout_seconds: float = 20
    analysis_timeout_seconds: float = 45
    authority_timeout_seconds: float = 120
    draft_timeout_seconds: float = 45
    # On by default: links never point at a real authority's email, WhatsApp or phone.
    demo_mode: bool = True
    # example.com is reserved for documentation, so mail to it reaches nobody.
    demo_email: str = "civicsignal-demo@example.com"

    @field_validator("gemini_model")
    @classmethod
    def empty_means_default(cls, value: str) -> str:
        # `GEMINI_MODEL=` in .env arrives as "", which must not become the model name.
        return value.strip() or DEFAULT_MODEL

    @field_validator("gemini_fallback_model")
    @classmethod
    def empty_means_default_fallback(cls, value: str) -> str:
        return value.strip() or DEFAULT_FALLBACK_MODEL
