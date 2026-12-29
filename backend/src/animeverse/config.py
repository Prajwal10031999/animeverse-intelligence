"""Application settings loaded from environment variables and an optional `.env` file.

Secrets (ANTHROPIC_API_KEY) are only read from the environment / `.env`, never logged and never sent to
the frontend.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]  # backend/src/animeverse -> project root
ALL_SOURCES = ("anilist", "jikan", "kitsu", "mangadex", "wikipedia")
LLM_PROVIDERS = ("none", "anthropic", "ollama", "demo")


def load_dotenv(path: Path) -> None:
    """Minimal `.env` reader: KEY=VALUE lines, `#` comments, optional quotes. Existing env vars win."""
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if re.fullmatch(r"[A-Z_][A-Z0-9_]*", key) and key not in os.environ:
            os.environ[key] = value


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


@dataclass
class Settings:
    host: str = "127.0.0.1"
    port: int = 8000
    data_dir: Path = field(default_factory=lambda: PROJECT_ROOT / "data")
    frontend_dist: Path = field(default_factory=lambda: PROJECT_ROOT / "frontend" / "dist")
    contact: str = "contact not configured"
    enabled_sources: tuple[str, ...] = ALL_SOURCES
    llm_provider: str = "none"
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-haiku-5-5"
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = ""
    allowed_origins: tuple[str, ...] = ("http://127.0.0.1:5173", "http://localhost:5173")
    wikipedia_language: str = "en"
    mcp_command: tuple[str, ...] = ()  # empty = `<python> -m wikipedia_mcp`
    request_timeout: float = 15.0
    log_level: str = "INFO"
    mode: str = "live"  # "live" normally; tests set "fixture"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "animeverse.sqlite3"

    @property
    def user_agent(self) -> str:
        from . import __version__

        return f"AnimeVerseIntelligence/{__version__} (local research app; {self.contact}) python-httpx"

    @property
    def self_origins(self) -> tuple[str, ...]:
        return (f"http://{self.host}:{self.port}", f"http://localhost:{self.port}", f"http://127.0.0.1:{self.port}")

    def public_dict(self) -> dict:
        """Settings safe to expose to the UI (no secrets)."""
        return {
            "llm_provider": self.llm_provider,
            "anthropic_model": self.anthropic_model if self.llm_provider == "anthropic" else None,
            "anthropic_key_present": bool(self.anthropic_api_key),
            "ollama_model": self.ollama_model or None,
            "enabled_sources": list(self.enabled_sources),
            "wikipedia_language": self.wikipedia_language,
            "mode": self.mode,
        }

    @classmethod
    def from_env(cls, env_file: Path | None = None) -> Settings:
        load_dotenv(env_file or PROJECT_ROOT / ".env")
        s = cls()
        s.host = _env("ANIMEVERSE_HOST", "127.0.0.1")
        try:
            s.port = int(_env("ANIMEVERSE_PORT", "8000"))
        except ValueError:
            s.port = 8000
        if _env("ANIMEVERSE_DATA_DIR"):
            s.data_dir = Path(_env("ANIMEVERSE_DATA_DIR")).expanduser().resolve()
        contact = _env("ANIMEVERSE_CONTACT")
        if contact:
            s.contact = re.sub(r"[^\w@.:/+\- ]", "", contact)[:120]
        sources = _env("ANIMEVERSE_ENABLED_SOURCES")
        if sources:
            s.enabled_sources = tuple(x for x in (p.strip().lower() for p in sources.split(",")) if x in ALL_SOURCES)
        provider = _env("LLM_PROVIDER", "none").lower()
        s.llm_provider = provider if provider in LLM_PROVIDERS else "none"
        s.anthropic_api_key = _env("ANTHROPIC_API_KEY")
        s.anthropic_model = _env("ANTHROPIC_MODEL", s.anthropic_model) or s.anthropic_model
        s.ollama_base_url = _env("OLLAMA_BASE_URL", s.ollama_base_url).rstrip("/")
        s.ollama_model = _env("OLLAMA_MODEL")
        origins = _env("ANIMEVERSE_ALLOWED_ORIGINS")
        if origins:
            s.allowed_origins = tuple(o.strip().rstrip("/") for o in origins.split(",") if o.strip())
        lang = _env("WIKIPEDIA_MCP_LANGUAGE", "en").lower()
        s.wikipedia_language = lang if re.fullmatch(r"[a-z]{2,3}", lang) else "en"
        s.log_level = _env("ANIMEVERSE_LOG_LEVEL", "INFO").upper()
        return s
