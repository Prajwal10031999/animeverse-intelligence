"""Extension point for official studio / publisher / serialization-platform sources.

Not implemented in v1. Arbitrary websites are NOT scraped. A future adapter must:
1. use a documented official API or feed (RSS/Atom/JSON) whose terms permit this use;
2. declare its allow-listed host(s) in a ProviderPolicy so SafeHttpClient enforces them;
3. emit SourceRecords / field observations with extraction_method='official_feed';
4. be registered in SourceRegistry so the health page reports it.
"""

from __future__ import annotations

from .base import Capabilities, SourceInfo

OFFICIAL_INFO = SourceInfo(
    id="official",
    name="Official studio & publisher sources",
    kind="extension",
    base_url="—",
    auth="—",
    capabilities=Capabilities(media_types=()),
    rate_limit="—",
    attribution="—",
    policy_url="—",
    notes=[
        "Extension point only. No official machine-readable feeds have been verified for v1, so nothing is "
        "fetched. See sources/official.py for the contract a future adapter must meet."
    ],
)
