"""Title normalisation and similarity scoring. Original strings are never modified in storage."""

from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher

_PUNCT_RE = re.compile(r"[^\w\s]", re.UNICODE)
_WS_RE = re.compile(r"\s+")
_ARTICLES = {"the", "a", "an"}
# Common romanisation variants (Hepburn long vowels written different ways).
_LONG_VOWELS = [("ou", "o"), ("oo", "o"), ("uu", "u"), ("aa", "a"), ("ii", "i"), ("ee", "e")]


def normalize_whitespace(text: str) -> str:
    return _WS_RE.sub(" ", text).strip()


def normalize_title(title: str) -> str:
    """NFKC → strip accents/macrons → casefold → punctuation to spaces → collapse whitespace."""
    if not title:
        return ""
    t = unicodedata.normalize("NFKC", title)
    # Strip accents/macrons from Latin letters only; kana dakuten (ベ vs ヘ) and Hangul must be preserved.
    chars = []
    for ch in t:
        decomposed = unicodedata.normalize("NFKD", ch)
        if decomposed and ord(decomposed[0]) < 0x0250:
            chars.append("".join(c for c in decomposed if not unicodedata.combining(c)))
        else:
            chars.append(ch)
    t = "".join(chars)
    t = t.casefold().replace("&", " and ")
    t = _PUNCT_RE.sub(" ", t)
    return normalize_whitespace(t)


def title_variants(title: str) -> set[str]:
    base = normalize_title(title)
    if not base:
        return set()
    out = {base}
    words = base.split()
    if words and words[0] in _ARTICLES and len(words) > 1:
        out.add(" ".join(words[1:]))
    folded = base
    for a, b in _LONG_VOWELS:
        folded = folded.replace(a, b)
    out.add(folded)
    out.add(base.replace(" ", ""))
    return out


def similarity(a: str, b: str) -> float:
    """0..1 similarity between two titles, robust to word order, articles and romanisation."""
    va, vb = title_variants(a), title_variants(b)
    if not va or not vb:
        return 0.0
    if va & vb:
        return 1.0
    best = 0.0
    for x in va:
        for y in vb:
            ratio = SequenceMatcher(None, x, y).ratio()
            sx, sy = " ".join(sorted(x.split())), " ".join(sorted(y.split()))
            ratio = max(ratio, SequenceMatcher(None, sx, sy).ratio())
            # Prefix bonus: "berserk" vs "berserk the golden age arc"
            if x and y and (y.startswith(x + " ") or x.startswith(y + " ")):
                ratio = max(ratio, 0.85)
            best = max(best, ratio)
    return round(best, 4)


def best_similarity(query: str, titles: list[str]) -> float:
    return max((similarity(query, t) for t in titles if t), default=0.0)
