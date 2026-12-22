from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = ROOT / ".env.txt"


def load_env_file(path: Path = ENV_FILE) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip().strip('"').strip("'").strip()
        if key.strip() and value:
            values[key.strip()] = value
    return values


def normalize_database_url(url: str) -> str:
    url = url.split("?", 1)[0].strip().strip('"').strip("'")
    if url.startswith("https://"):
        raise ValueError(
            "DATABASE_URL is a Supabase project URL. Use the Postgres connection string "
            "from Settings -> Database -> Connection string (Session or Transaction pooler)."
        )
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://") :]
    if not url.startswith("postgresql://"):
        raise ValueError("DATABASE_URL must start with postgresql://")
    if not url.startswith("postgresql+psycopg2://"):
        url = "postgresql+psycopg2://" + url[len("postgresql://") :]
    return url


@dataclass(frozen=True)
class Settings:
    database_url: str
    groq_api_key: str = ""
    llm_provider: str = "groq"
    eta_speed_kmh: float = 30.0
    default_budget: int = 1000
    eval_rate_limit_per_minute: int = 10
    preview_ttl_minutes: int = 10
    high_value_threshold: int = 2000

    @classmethod
    def from_env(cls) -> "Settings":
        env = load_env_file()
        database_url = os.environ.get("DATABASE_URL") or env.get("DATABASE_URL", "")
        if not database_url:
            raise ValueError("DATABASE_URL is missing from .env.txt")
        return cls(
            database_url=normalize_database_url(database_url),
            groq_api_key=os.environ.get("GROQ_API_KEY")
            or os.environ.get("groq_api_key")
            or env.get("groq_api_key", ""),
            llm_provider=os.environ.get("LLM_PROVIDER") or env.get("LLM_PROVIDER", "groq"),
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings.from_env()
