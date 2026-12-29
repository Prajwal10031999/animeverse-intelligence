"""Configuration from environment variables (no secrets are needed for Wikipedia)."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field

from . import __version__

# Languages we allow. Restricting the language code also restricts the outbound host
# to <lang>.wikipedia.org, which is part of our SSRF protection.
SUPPORTED_LANGUAGES: frozenset[str] = frozenset(
    {
        "en",
        "ja",
        "ko",
        "zh",
        "fr",
        "de",
        "es",
        "it",
        "pt",
        "ru",
        "id",
        "vi",
        "th",
        "pl",
        "nl",
        "ar",
        "tr",
        "uk",
    }
)
_LANG_RE = re.compile(r"^[a-z]{2,3}$")


def _int_env(name: str, default: int, lo: int, hi: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = int(raw)
    except ValueError:
        return default
    return max(lo, min(hi, value))


def _float_env(name: str, default: float, lo: float, hi: float) -> float:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = float(raw)
    except ValueError:
        return default
    return max(lo, min(hi, value))


@dataclass(frozen=True)
class Settings:
    default_language: str = "en"
    contact: str = "contact not configured"
    timeout_seconds: float = 10.0
    max_retries: int = 3
    min_interval_seconds: float = 0.2
    max_response_bytes: int = 4_000_000
    cache_ttl_seconds: int = 3600
    cache_max_entries: int = 256
    supported_languages: frozenset[str] = field(default_factory=lambda: SUPPORTED_LANGUAGES)

    @property
    def user_agent(self) -> str:
        # Wikimedia User-Agent policy: identify the tool and give a way to contact the operator.
        return f"AnimeVerseIntelligence-WikipediaMCP/{__version__} ({self.contact}) python-httpx"

    @classmethod
    def from_env(cls) -> Settings:
        lang = os.environ.get("WIKIPEDIA_MCP_LANGUAGE", "en").strip().lower()
        if lang not in SUPPORTED_LANGUAGES:
            lang = "en"
        contact = os.environ.get("WIKIPEDIA_MCP_CONTACT", "").strip() or "contact not configured"
        # Keep the header printable and short.
        contact = re.sub(r"[^\w@.:/+\- ]", "", contact)[:120]
        return cls(
            default_language=lang,
            contact=contact,
            timeout_seconds=_float_env("WIKIPEDIA_MCP_TIMEOUT", 10.0, 1.0, 60.0),
            max_retries=_int_env("WIKIPEDIA_MCP_MAX_RETRIES", 3, 0, 5),
        )

    def validate_language(self, language: str | None) -> str:
        lang = (language or self.default_language).strip().lower()
        if not _LANG_RE.match(lang) or lang not in self.supported_languages:
            from .errors import InvalidInputError

            raise InvalidInputError(
                f"Unsupported language code '{language}'. Supported: {', '.join(sorted(self.supported_languages))}"
            )
        return lang
