"""Environment settings with zero-key boot defaults."""

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

SERVER_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = SERVER_DIR / "data"
STATIC_DIR = SERVER_DIR / "static"
DRUG_SCHEDULES_PATH = DATA_DIR / "drug_schedules.json"


class Settings(BaseSettings):
    """Runtime configuration loaded optionally from environment or .env."""

    APP_NAME: str = "Sahayak"
    APP_ENV: str = "development"
    HOST: str = "0.0.0.0"
    PORT: int = 3000

    # Empty defaults enable zero-key local SQLite + Voice Simulation boot
    DATABASE_URL: str = ""
    SARVAM_API_KEY: str = ""
    OPENROUTER_API_KEY: str = ""

    SARVAM_BASE_URL: str = "https://api.sarvam.ai"
    SARVAM_STT_MODEL: str = "saaras:v4"
    SARVAM_STT_MODE: str = "codemix"
    SARVAM_TTS_MODEL: str = "bulbul:v4-flash"
    SARVAM_TTS_PACE: float = 0.85

    OPENROUTER_BASE_URL: str = "https://openrouter.ai/api/v1"
    OPENROUTER_MODEL: str = "google/gemini-2.5-flash"
    OPENROUTER_FALLBACK_MODEL: str = "openai/gpt-4o-mini"

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )


def get_settings() -> Settings:
    """Create a fresh Settings instance reflecting current environment variables."""
    return Settings()


settings = get_settings()
