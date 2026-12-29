from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore")
    database_url: str = "sqlite:///./dealforge.db"
    jwt_secret: str = ""
    token_minutes: int = 480
    demo_seed: bool = False
    public_registration: bool = True
    public_demo: bool = True
    demo_session_minutes: int = Field(default=480, ge=15, le=1440)
    ai_workspace_daily_limit: int = Field(default=5, ge=0)
    ai_demo_daily_limit: int = Field(default=10, ge=0)
    ai_global_daily_limit: int = Field(default=20, ge=0)
    ai_global_monthly_limit: int = Field(default=100, ge=0)
    ai_max_output_tokens: int = Field(default=4096, ge=256, le=8192)
    llm_api_key: str = ""
    llm_base_url: str = "https://api.openai.com/v1"
    llm_model: str = "gpt-4.1-mini"
    frontend_dir: Path = Path(__file__).resolve().parents[2] / "frontend" / "dist"


@lru_cache
def settings() -> Settings:
    return Settings()
