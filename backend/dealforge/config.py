from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore")
    database_url: str = "sqlite:///./dealforge.db"
    jwt_secret: str = ""
    token_minutes: int = 480
    demo_seed: bool = False
    llm_api_key: str = ""
    llm_base_url: str = "https://api.openai.com/v1"
    llm_model: str = "gpt-4.1-mini"
    frontend_dir: Path = Path(__file__).resolve().parents[2] / "frontend" / "dist"


@lru_cache
def settings() -> Settings:
    return Settings()
