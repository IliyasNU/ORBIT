"""Runtime configuration. Every value can be set through ORBIT_* environment variables."""

from __future__ import annotations

import os
import secrets
import time
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ORBIT_", env_file=".env", extra="ignore")

    env: Literal["production", "development", "test"] = "production"
    database_url: str = "postgresql+psycopg://orbit:orbit@localhost:5432/orbit"
    data_dir: Path = Path("./data")
    static_dir: Path | None = None
    public_url: str = "http://localhost:8000"

    # Signing/encryption key. When empty, a key is generated once and kept in data_dir.
    secret_key: str = ""

    # "first": only the first account can be created; "open": anyone; "closed": nobody.
    signup: Literal["first", "open", "closed"] = "first"
    session_days: int = 60
    max_upload_mb: int = 25

    # Optional server-wide AI provider. Users can override it in their settings.
    llm_provider: Literal["", "anthropic", "openai"] = ""
    llm_model: str = ""
    llm_api_key: str = ""
    llm_base_url: str = ""
    # When false, users may only use the server-wide provider, not their own endpoint.
    llm_user_providers: bool = True

    vapid_subject: str = ""
    run_worker: bool = True

    @property
    def cookie_secure(self) -> bool:
        return self.public_url.startswith("https://")

    @property
    def files_dir(self) -> Path:
        return self.data_dir / "files"


@lru_cache
def settings() -> Settings:
    s = Settings()
    s.data_dir.mkdir(parents=True, exist_ok=True)
    s.files_dir.mkdir(parents=True, exist_ok=True)
    if not s.secret_key:
        s.secret_key = _persistent_secret(s.data_dir / "secret.key")
    return s


def _read_secret(path: Path) -> str:
    for _ in range(20):
        if value := path.read_text().strip():
            return value
        time.sleep(0.05)  # another worker is still writing
    raise RuntimeError(f"{path} is empty. Restore it from a backup, or delete it: stored API keys must then be entered again.")


def _persistent_secret(path: Path) -> str:
    if path.exists():
        return _read_secret(path)
    value = secrets.token_urlsafe(48)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:  # another worker won the race
        return _read_secret(path)
    with os.fdopen(fd, "w") as fh:
        fh.write(value)
    return value
