"""Group provider records that describe the same work — ONLY via provider-declared identifiers.

Two records are merged when one provider explicitly states the other's ID (AniList `idMal`, MangaDex
`links.al/mal/kt`, Kitsu `mappings`) for the same media type. Equal titles never merge records.
"""

from __future__ import annotations

from ..models.domain import SourceRecord


def identity_keys(rec: SourceRecord) -> set[tuple[str, str, str]]:
    mt = rec.media_type.value
    keys = {(rec.provider, mt, rec.provider_id)}
    c = rec.cross_ids
    if c.anilist:
        keys.add(("anilist", mt, c.anilist))
    if c.mal:
        keys.add(("jikan", mt, c.mal))
    if c.kitsu:
        keys.add(("kitsu", mt, c.kitsu))
    if c.mangadex:
        keys.add(("mangadex", mt, c.mangadex))
    return keys


def cluster(records: list[SourceRecord]) -> list[list[SourceRecord]]:
    parent = list(range(len(records)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    owner: dict[tuple[str, str, str], int] = {}
    for i, rec in enumerate(records):
        for key in identity_keys(rec):
            if key in owner:
                a, b = find(i), find(owner[key])
                if a != b:
                    parent[max(a, b)] = min(a, b)
            else:
                owner[key] = i
    groups: dict[int, list[SourceRecord]] = {}
    for i, rec in enumerate(records):
        groups.setdefault(find(i), []).append(rec)
    # keep the original order of first appearance
    return [groups[k] for k in sorted(groups)]
