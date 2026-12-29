"""Source registry: adapter lookup, enable/disable policy, and evidence-based health states.

A source is only ever reported `connected_verified` after a real network call to it succeeded in this
installation. Configuration alone is never treated as health.
"""

from __future__ import annotations

import time
from dataclasses import asdict
from typing import Any

from ..db import Database, utc_now
from ..http import SafeHttpClient, SourceError, within_budget
from .anilist import AniListAdapter
from .base import SourceAdapter
from .jikan import JikanAdapter
from .kitsu import KitsuAdapter
from .mangadex import MangaDexAdapter
from .official import OFFICIAL_INFO
from .wikipedia_mcp import McpSupervisor, WikipediaSource

STATES = (
    "connected_verified",
    "configured_not_verified",
    "temporarily_unavailable",
    "missing_credentials",
    "disabled",
    "not_implemented",
)
WORK_SOURCES = ("anilist", "jikan", "kitsu", "mangadex")
CHECK_BUDGET = 15.0  # "Check connection now" gives up after this many seconds


class SourceRegistry:
    def __init__(
        self,
        db: Database,
        http: SafeHttpClient,
        supervisor: McpSupervisor,
        env_enabled: tuple[str, ...],
        simulated: bool = False,
    ):
        self.db = db
        self.http = http
        # True when upstream answers come from test fixtures (mode != "live"): health details say so explicitly.
        self.simulated = simulated
        self.adapters: dict[str, SourceAdapter] = {
            "anilist": AniListAdapter(http),
            "jikan": JikanAdapter(http),
            "kitsu": KitsuAdapter(http),
            "mangadex": MangaDexAdapter(http),
        }
        self.wikipedia = WikipediaSource(supervisor)
        self.env_enabled = set(env_enabled)
        http.on_network_result = self._on_network_result
        self.wikipedia.on_result = self._on_network_result

    def _on_network_result(self, provider: str, ok: bool, detail: str | None) -> None:
        if provider in (*WORK_SOURCES, "wikipedia"):
            self.record(provider, ok, detail or ("live request succeeded" if ok else "request failed"))

    # ------------------------------------------------------------------ policy
    def is_enabled(self, provider: str) -> bool:
        row = self.db.one("SELECT value FROM settings WHERE key = ?", (f"source.{provider}.enabled",))
        if row is not None:
            return row["value"] == "1"
        return provider in self.env_enabled

    def set_enabled(self, provider: str, enabled: bool) -> None:
        if provider not in (*WORK_SOURCES, "wikipedia"):
            raise KeyError(provider)
        self.db.execute(
            "INSERT OR REPLACE INTO settings(key, value) VALUES (?, ?)",
            (f"source.{provider}.enabled", "1" if enabled else "0"),
        )

    def enabled_work_adapters(self) -> list[SourceAdapter]:
        return [a for k, a in self.adapters.items() if self.is_enabled(k)]

    # ------------------------------------------------------------------ health evidence
    def record(self, provider: str, ok: bool, detail: str | None = None, latency_ms: int | None = None) -> None:
        state = "connected_verified" if ok else "temporarily_unavailable"
        if self.simulated:
            plain = (detail or "").replace("live ", "")
            detail = f"SIMULATED (sample-data fixture, not a live connection): {plain}".rstrip(": ")
        self.db.execute(
            "INSERT OR REPLACE INTO source_health(provider, state, detail, checked_at, latency_ms) VALUES (?,?,?,?,?)",
            (provider, state, detail, utc_now(), latency_ms),
        )

    def record_error(self, err: SourceError) -> None:
        if err.kind in ("unavailable", "timeout", "rate_limited", "bad_response", "auth", "blocked", "query_error"):
            self.record(err.provider, False, f"{err.kind}: {err.message}")

    def _health_row(self, provider: str) -> dict[str, Any] | None:
        row = self.db.one("SELECT * FROM source_health WHERE provider = ?", (provider,))
        return dict(row) if row else None

    def status(self, provider: str) -> dict[str, Any]:
        row = self._health_row(provider)
        if not self.is_enabled(provider):
            state = "disabled"
        elif row is None:
            state = "configured_not_verified"
        else:
            state = row["state"]
        return {
            "state": state,
            "simulated": self.simulated,
            "detail": row["detail"] if row else None,
            "checked_at": row["checked_at"] if row else None,
            "latency_ms": row["latency_ms"] if row else None,
        }

    def describe(self) -> list[dict[str, Any]]:
        out = []
        for key, adapter in self.adapters.items():
            out.append({**_info_dict(adapter.info), "enabled": self.is_enabled(key), **self.status(key)})
        wiki = {**_info_dict(self.wikipedia.info), "enabled": self.is_enabled("wikipedia"), **self.status("wikipedia")}
        sup = self.wikipedia.mcp
        wiki["mcp"] = {
            "running": sup.running,
            "tools": sorted(sup.tools),
            "last_error": sup.last_error,
            "starts": sup.starts,
        }
        if wiki["enabled"] and not sup.running and wiki["state"] == "connected_verified":
            wiki["state"] = "temporarily_unavailable"
            wiki["detail"] = f"MCP server not running ({sup.last_error or 'starting'})"
        out.append(wiki)
        out.append(
            {
                **_info_dict(OFFICIAL_INFO),
                "enabled": False,
                "state": "not_implemented",
                "detail": None,
                "checked_at": None,
                "latency_ms": None,
            }
        )
        return out

    async def check(self, provider: str) -> dict[str, Any]:
        """Run a live health check now and store the result."""
        if provider == "official":
            return {"state": "not_implemented"}
        if not self.is_enabled(provider):
            return self.status(provider)
        target = self.wikipedia if provider == "wikipedia" else self.adapters[provider]
        self.http.reset(provider)  # a manual check always makes a real request
        start = time.monotonic()
        try:
            await within_budget(self.http, provider, CHECK_BUDGET, target.health_check)
        except SourceError as exc:
            self.record(provider, False, f"{exc.kind}: {exc.message}")
        except Exception as exc:  # noqa: BLE001
            self.record(provider, False, f"error: {type(exc).__name__}")
        else:
            self.record(provider, True, "live health check succeeded", int((time.monotonic() - start) * 1000))
        return self.status(provider)


def _info_dict(info) -> dict[str, Any]:
    d = asdict(info)
    d["capabilities"] = asdict(info.capabilities)
    return d
