"""Environment-driven settings for Paku Trace backend."""

from __future__ import annotations

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "local"
    data_origin: str = "SIMULATED_DEMO"
    export_max_bytes: int = 25 * 1024 * 1024  # 25 MB EUDR consolidated limit

    database_url: str = ""
    redis_url: str = ""

    storage_backend: str = "local"  # local | obs
    local_storage_dir: str = str(Path(__file__).resolve().parents[1] / "local_storage")
    obs_endpoint: str = "https://obs.<region>.myhuaweicloud.com"
    obs_bucket: str = "paku-trace-archive"
    obs_access_key: str = ""
    obs_secret_key: str = ""

    inference_backend: str = "local"  # local | modelarts
    modelarts_endpoint: str = ""
    modelarts_token: str = ""

    llm_provider: str = "mock"  # mock | ollama | maas


settings = Settings()
