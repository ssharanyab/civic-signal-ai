from pathlib import Path

from dotenv import load_dotenv
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]
DEFAULT_MODEL = "gemini-3.8-flash"

# The Google SDK reads its key from the process environment, not from Settings.
load_dotenv(BACKEND_DIR / ".env")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    gemini_api_key: str = ""
    gemini_model: str = DEFAULT_MODEL
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'data' / 'civicsignal.db').as_posix()}"
    media_dir: Path = BACKEND_DIR / "data" / "media"
    analysis_timeout_seconds: float = 60

    @field_validator("gemini_model")
    @classmethod
    def empty_means_default(cls, value: str) -> str:
        # `GEMINI_MODEL=` in .env arrives as "", which must not become the model name.
        return value.strip() or DEFAULT_MODEL
