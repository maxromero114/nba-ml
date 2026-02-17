from pydantic_settings import BaseSettings, SettingsConfigDict
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR.parent / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # BallDontLie
    balldontlie_api_key: str = ""

    # stats.nba.com
    nba_stats_request_delay: float = 2.0  # seconds between requests

    # Cache
    cache_dir: str = str(BASE_DIR / "cache_store")

    # ML
    ml_artifacts_dir: str = str(BASE_DIR / "ml_artifacts")

    # Server
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    log_level: str = "INFO"

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",")]

    # Current NBA season string
    nba_season: str = "2024-25"


settings = Settings()
