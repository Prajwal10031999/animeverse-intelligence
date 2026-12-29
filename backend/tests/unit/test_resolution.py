from __future__ import annotations

import pytest

from animeverse.models.domain import (
    ContentType,
    CrossIds,
    FuzzyDate,
    MediaType,
    ReleaseStatus,
    SourceRecord,
    Titles,
    make_ref,
    parse_ref,
)
from animeverse.resolution import classify
from animeverse.resolution.clustering import cluster
from animeverse.resolution.normalize import normalize_title, similarity
from animeverse.resolution.reconcile import reconcile, reconcile_field


def rec(provider, pid, title="Berserk", media="manga", cross=None, **kw):
    return SourceRecord(provider=provider, provider_id=str(pid), media_type=MediaType(media),
                        ref=make_ref(provider, media, pid), url=f"https://x/{pid}", titles=Titles(preferred=title),
                        cross_ids=cross or CrossIds(), retrieved_at="2026-10-14T00:00:00Z", **kw)


# ---------------------------------------------------------------- normalisation
@pytest.mark.parametrize("a,b", [
    ("Shingeki no Kyojin", "SHINGEKI NO KYOJIN"), ("Frieren: Beyond Journey's End", "Frieren Beyond Journeys End"),
    ("Ｂｅｒｓｅｒｋ", "Berserk"), ("Shōjo", "Shojo"), ("Kenpū Denki", "Kenpuu Denki"),
])
def test_equivalent_titles(a, b):
    assert similarity(a, b) == 1.0


def test_normalize_keeps_cjk_and_strips_punctuation():
    assert normalize_title("ベルセルク!") == "ベルセルク"
    assert normalize_title("  Solo   Leveling ") == "solo leveling"


def test_similarity_orders_sensibly():
    assert similarity("Berserk", "Berserk: The Golden Age Arc") >= 0.85
    assert similarity("Naruto", "Boruto") < 0.9
    assert similarity("Monster", "Monster Musume") < similarity("Monster", "Monster")


# ---------------------------------------------------------------- classification
@pytest.mark.parametrize("fmt,country,expected", [
    ("MANGA", "KR", ContentType.manhwa), ("MANGA", "CN", ContentType.manhua), ("MANGA", "JP", ContentType.manga),
    ("MOVIE", "JP", ContentType.anime_movie), ("NOVEL", "JP", ContentType.novel), ("WEIRD", None,
                                                                                    ContentType.unknown),
])
def test_anilist_content_type(fmt, country, expected):
    assert classify.anilist_content_type(fmt, country) == expected


def test_status_mapping_never_guesses():
    assert classify.anilist_status("HIATUS") == ReleaseStatus.hiatus
    assert classify.jikan_status("Publishing") == ReleaseStatus.releasing
    assert classify.kitsu_status("tba") == ReleaseStatus.announced
    assert classify.mangadex_status("cancelled") == ReleaseStatus.cancelled
    assert classify.jikan_status("something new") == ReleaseStatus.unknown


def test_filters():
    m = classify.matches_filter
    assert m(ContentType.manhwa, "manga", "KR", [], "manhwa")
    assert m(ContentType.manhwa, "manga", "KR", ["Long Strip"], "webtoon")
    assert not m(ContentType.manga, "manga", "JP", [], "webtoon")
    assert m(ContentType.novel, "manga", "JP", [], "light_novel")
    assert m(ContentType.novel, "manga", "KR", [], "web_novel")
    assert not m(ContentType.anime_tv, "anime", "JP", [], "manga")


# ---------------------------------------------------------------- identity / clustering
def test_same_title_without_ids_never_merges():
    groups = cluster([rec("anilist", 1, "Monster"), rec("jikan", 9, "Monster"), rec("kitsu", 3, "Monster")])
    assert len(groups) == 3


def test_merge_via_declared_ids():
    a = rec("anilist", 30002, cross=CrossIds(anilist="30002", mal="2"))
    j = rec("jikan", 2, cross=CrossIds(mal="2"))
    md = rec("mangadex", "uuid-1", cross=CrossIds(mangadex="uuid-1", anilist="30002"))
    other = rec("jikan", 33, media="anime", cross=CrossIds(mal="33"))
    groups = cluster([a, j, md, other])
    assert sorted(len(g) for g in groups) == [1, 3]


def test_ids_of_different_media_types_do_not_merge():
    manga = rec("anilist", 21, media="manga", cross=CrossIds(anilist="21", mal="21"))
    anime = rec("jikan", 21, media="anime", cross=CrossIds(mal="21"))
    assert len(cluster([manga, anime])) == 2


def test_ref_parsing():
    assert parse_ref("mangadex:manga:32d76d19-8a05-4db0-9fc2-e0b0648fe9d0")[0] == "mangadex"
    for bad in ("", "anilist:21", "evil:manga:1", "anilist:manga:../../x", "anilist:manga:1;drop"):
        with pytest.raises(ValueError):
            parse_ref(bad)


# ---------------------------------------------------------------- reconciliation
def test_priority_selection_and_conflict():
    a = rec("anilist", 1, media="anime", episodes=25)
    j = rec("jikan", 1, media="anime", episodes=26)
    k = rec("kitsu", 1, media="anime", episodes=None)
    f = reconcile_field("episodes", [j, k, a])
    assert f.value == 25 and f.provider == "anilist" and f.conflict
    assert [o.status for o in f.observations] == ["selected", "conflicts", "ignored_null"]


def test_less_precise_dates_are_compatible():
    a = rec("anilist", 1, start_date=FuzzyDate(year=2016, month=7, day=1))
    m = rec("mangadex", 1, start_date=FuzzyDate(year=2016))
    f = reconcile_field("start_date", [a, m])
    assert f.value == "2016-07-01" and not f.conflict and f.observations[1].status == "agrees"


def test_unknown_stays_unknown_with_explanation():
    a = rec("anilist", 1, chapters=None, status=ReleaseStatus.releasing)
    f = reconcile_field("chapters", [a])
    assert f.value is None and "still releasing" in f.note


def test_fallback_to_lower_priority_when_higher_is_null():
    a = rec("anilist", 1, volumes=None)
    j = rec("jikan", 1, volumes=41)
    assert reconcile_field("volumes", [a, j]).provider == "jikan"


def test_full_reconcile_has_all_fields():
    out = reconcile([rec("anilist", 1)])
    assert {"english_title", "status", "start_date", "episodes", "chapters"} <= set(out)
