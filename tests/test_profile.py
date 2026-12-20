import pytest
from sqlmodel import SQLModel, Session, create_engine

from tastearr import profile
from tastearr.clients.lidarr import LidarrArtist
from tastearr.models import AppSetting, GenrePreference
from tastearr.profile import build_profile, is_excluded, score_suggestion, love_bonus_from_config


def test_build_profile_counts():
    lib = [LidarrArtist(foreign_artist_id="1", artist_name="A", genres=["Rock", "Indie"]),
           LidarrArtist(foreign_artist_id="2", artist_name="B", genres=["Rock"])]
    assert build_profile(lib) == {"Rock": 2, "Indie": 1}


def test_exclude_bare_pop_exact_only():
    assert is_excluded("Pop", ["Pop"]) is True
    assert is_excluded("Art Pop", ["Pop"]) is False
    assert is_excluded("pop", ["Pop"]) is True


def test_exclude_hiphop_substring():
    assert is_excluded("Conscious Hip Hop", ["Hip Hop"]) is True
    assert is_excluded("Trap Metal", ["Trap"]) is True


def test_score_and_compatible():
    weights = {"Rock": 3, "Indie": 1}
    score, compat = score_suggestion(["Rock", "Unknown"], weights, {"pop": "block"}, {})
    assert score == 3.0 and compat is True
    score, compat = score_suggestion(["Rock", "Pop"], weights, {"pop": "block"}, {})
    assert compat is False  # blocked genre present
    score, compat = score_suggestion(["Unknown"], weights, {"pop": "block"}, {})
    assert score == 0.0 and compat is False  # no overlap


def test_love_bonus_from_config():
    assert love_bonus_from_config({"love_bonus": "40"}) == 40
    assert love_bonus_from_config({"love_bonus": "abc"}) == 25
    assert love_bonus_from_config({"love_bonus": ""}) == 25
    assert love_bonus_from_config({}) == 25


def _s():
    eng = create_engine("sqlite://")
    SQLModel.metadata.create_all(eng)
    return Session(eng)


def test_set_and_load_genre_prefs_round_trip():
    with _s() as s:
        assert profile.set_genre_tier(s, "Electronic", "love") == "love"
        assert profile.set_genre_tier(s, "  POP ", "block") == "block"
        prefs = profile.load_genre_prefs(s)
        assert prefs == {"electronic": "love", "pop": "block"}  # casefolded keys


def test_set_neutral_deletes_row():
    with _s() as s:
        profile.set_genre_tier(s, "Techno", "love")
        assert profile.set_genre_tier(s, "Techno", "neutral") == "neutral"
        assert profile.load_genre_prefs(s) == {}
        assert s.get(GenrePreference, "techno") is None


def test_set_invalid_tier_raises():
    with _s() as s:
        with pytest.raises(ValueError):
            profile.set_genre_tier(s, "Jazz", "meh")


from tastearr.profile import score_suggestion, LOVE_BONUS_DEFAULT


def test_neutral_scoring_matches_library_counts():
    w = {"Electronic": 10, "Ambient": 3}
    score, compat = score_suggestion(["Electronic", "Ambient"], w, {}, {})
    assert score == 13.0 and compat is True


def test_love_adds_bonus_and_makes_zero_owned_compatible():
    # "Shoegaze" not owned (weight 0) but loved -> scores LOVE_BONUS, compatible
    score, compat = score_suggestion(["Shoegaze"], {}, {"shoegaze": "love"}, {})
    assert score == float(LOVE_BONUS_DEFAULT) and compat is True


def test_love_bonus_stacks_on_weight():
    score, _ = score_suggestion(["Techno"], {"Techno": 4}, {"techno": "love"}, {}, love_bonus=25)
    assert score == 29.0


def test_block_excludes_even_with_other_matches():
    score, compat = score_suggestion(
        ["Electronic", "Pop"], {"Electronic": 10}, {"pop": "block"}, {})
    assert compat is False           # a blocked genre kills compatibility
    assert score == 10.0             # blocked genre contributes nothing; others still sum


def test_block_wins_over_love():
    _, compat = score_suggestion(
        ["Pop"], {"Pop": 5}, {"pop": "block"}, {})
    assert compat is False


def test_no_matches_is_incompatible():
    score, compat = score_suggestion(["Unknown"], {}, {}, {})
    assert score == 0.0 and compat is False


def test_score_macro_block_cascades():
    # a suggestion whose only genre inherits a blocked macro -> incompatible
    score, compat = score_suggestion(["House"], {"House": 5}, {}, {"electronic": "block"})
    assert compat is False


def test_score_explicit_child_love_overrides_macro_block():
    score, compat = score_suggestion(
        ["Deep House"], {"Deep House": 2}, {"deep house": "love"}, {"electronic": "block"}, love_bonus=25)
    assert compat is True and score == 27.0


def test_score_macro_love_boosts():
    score, _ = score_suggestion(["Techno"], {"Techno": 3}, {}, {"electronic": "love"}, love_bonus=25)
    assert score == 28.0


from tastearr.models import Suggestion, AlbumDetail


def _sugg(s, genres):
    row = Suggestion(artist_mbid="a", artist_name="A", album_name="B", year=2025,
                     sources=["aoty"], genres=genres, state="pending", album_mbid="rg")
    s.add(row); s.commit()


def test_seed_blocks_excluded_genres_from_db():
    with _s() as s:
        _sugg(s, ["Electronic", "Trap"])
        s.add(AlbumDetail(album_mbid="rg2", artist_mbid="a2", tracklist=[],
                          artist_tags=[], artist_links=[], album_genres=["Dream Pop"]))
        s.commit()
        n = profile.seed_genre_prefs_from_excludes(s, ["Pop", "Trap"])
        # "Trap" exact-substring match; "Dream Pop" is NOT matched — "pop" is exact-only (_EXACT)
        prefs = profile.load_genre_prefs(s)
        assert prefs.get("trap") == "block"
        assert "electronic" not in prefs
        assert prefs.get("dream pop") is None
        assert n >= 1
        assert s.get(AppSetting, "genre_prefs_seeded") is not None


def test_seed_is_noop_when_table_already_seeded():
    with _s() as s:
        s.add(AppSetting(key="genre_prefs_seeded", value="1"))
        s.commit()
        n = profile.seed_genre_prefs_from_excludes(s, ["Pop"])
        assert n == 0
        assert profile.load_genre_prefs(s) == {}


def test_seed_empty_excludes_is_noop():
    with _s() as s:
        _sugg(s, ["Pop"])
        assert profile.seed_genre_prefs_from_excludes(s, []) == 0
        assert profile.load_genre_prefs(s) == {}


def test_seed_runs_once_even_after_tiers_cleared():
    with _s() as s:
        _sugg(s, ["Trap"])
        n = profile.seed_genre_prefs_from_excludes(s, ["Trap"])
        assert n == 1
        assert profile.load_genre_prefs(s) == {"trap": "block"}
        for row in s.exec(profile.select(GenrePreference)).all():
            s.delete(row)
        s.commit()
        assert profile.load_genre_prefs(s) == {}
        n2 = profile.seed_genre_prefs_from_excludes(s, ["Trap"])
        assert n2 == 0
        assert profile.load_genre_prefs(s) == {}


from tastearr.clients.lidarr import LidarrArtist
from tastearr.profile import build_taste


def _artist(name, genres, albums=1, added=None):
    return LidarrArtist(foreign_artist_id=name, artist_name=name, genres=genres,
                        album_count=albums, added=added)


def test_build_taste_shape_and_values():
    artists = [
        _artist("Aphex Twin", ["Electronic", "Ambient"], albums=12, added="2021-01-01"),
        _artist("Boards of Canada", ["Electronic"], albums=6, added="2022-06-01"),
        _artist("Radiohead", ["Art Rock"], albums=9, added="2020-01-01"),
    ]
    years = [1994, 1998, 2001, 2013, 2021]
    prefs = {"electronic": "love", "pop": "block"}
    t = build_taste(artists, years, prefs, {})

    assert t["total_artists"] == 3
    assert t["total_albums"] == 27
    assert t["total_genres"] == 3
    # top genre is Electronic (2 artists), share 1.0, tier reflects prefs
    assert t["top_genres"][0] == {"genre": "Electronic", "weight": 2, "share": 1.0, "tier": "love"}
    # non-top genre: Ambient (weight 1) has a fractional share, not 1.0
    assert t["top_genres"][1] == {"genre": "Ambient", "weight": 1, "share": 0.5, "tier": "neutral"}
    # top artist by album_count
    assert t["top_artists"][0] == {"name": "Aphex Twin", "album_count": 12}
    # eras bucketed by decade
    eras = {e["decade"]: e["count"] for e in t["eras"]}
    assert eras == {1990: 2, 2000: 1, 2010: 1, 2020: 1}
    # loved/blocked lists (blocked "pop" isn't in library -> weight 0, display falls back to key)
    assert {"genre": "Electronic", "weight": 2} in t["loved"]
    assert any(b["genre"].lower() == "pop" for b in t["blocked"])
    # summary: top_share = 2/4 = 0.5 -> eclecticness 0.5 -> "Varied"; exact headline string
    assert t["summary"]["eclecticness"] == 0.5
    assert t["summary"]["label"] == "Varied"
    assert t["summary"]["headline"] == "Varied · 3 genres · leans Electronic & Ambient"
    # recent newest-first by added
    assert t["recent"][0]["name"] == "Boards of Canada"


def test_build_taste_recent_skips_none_added():
    artists = [
        _artist("A", ["Rock"], added="2021-01-01"),
        _artist("B", ["Rock"], added="2023-01-01"),
        _artist("C", ["Rock"], added=None),
    ]
    t = build_taste(artists, [], {}, {})
    names = [r["name"] for r in t["recent"]]
    assert names == ["B", "A"]  # newest-first
    assert "C" not in names    # None-added artist excluded


def test_build_taste_empty_library():
    t = build_taste([], [], {"pop": "block"}, {})
    assert t["total_artists"] == 0 and t["top_genres"] == [] and t["eras"] == []
    assert t["summary"]["headline"] == ""
    assert t["summary"]["label"] == ""
    assert t["summary"]["eclecticness"] == 0.0
    assert any(b["genre"].lower() == "pop" for b in t["blocked"])  # prefs still surface


def test_macro_tier_round_trip_and_load_split():
    with _s() as s:
        assert profile.set_macro_tier(s, "Hip Hop", "block") == "block"
        assert profile.set_genre_tier(s, "Techno", "love") == "love"
        assert profile.load_genre_prefs(s) == {"techno": "love"}      # excludes macro rows
        assert profile.load_macro_prefs(s) == {"hip hop": "block"}    # prefix stripped, casefold
        assert profile.set_macro_tier(s, "Hip Hop", "neutral") == "neutral"
        assert profile.load_macro_prefs(s) == {}


def test_effective_tier_precedence():
    from tastearr.profile import effective_tier
    gp, mp = {"techno": "love"}, {"electronic": "block"}
    assert effective_tier("Techno", gp, mp) == "love"      # explicit genre wins
    assert effective_tier("House", gp, mp) == "block"       # inherits Electronic macro
    assert effective_tier("Jazz", gp, mp) == "neutral"      # neither
    # explicit child Love overrides a blocked macro
    assert effective_tier("Deep House", {"deep house": "love"}, {"electronic": "block"}) == "love"


def test_build_taste_macro_groups():
    artists = [
        _artist("A", ["Techno", "House"], albums=1),   # both -> Electronic
        _artist("B", ["Techno"], albums=1),            # Techno again -> weight 2
        _artist("C", ["Rock"], albums=1),
    ]
    t = build_taste(artists, [], {"techno": "love"}, {"electronic": "block"})
    mg = {g["macro"]: g for g in t["macro_groups"]}
    assert set(mg) == {"Electronic", "Rock"}
    e = mg["Electronic"]
    assert e["weight"] == 3 and e["tier"] == "block"          # macro tier from macro_prefs
    kids = {c["genre"]: c for c in e["genres"]}
    assert kids["Techno"]["weight"] == 2 and kids["Techno"]["tier"] == "love" and kids["Techno"]["explicit"] is True
    assert kids["House"]["tier"] == "block" and kids["House"]["explicit"] is False   # inherits macro block
    # Electronic (weight 3) sorts before Rock (weight 1); "Other" would be last if present
    assert [g["macro"] for g in t["macro_groups"]] == ["Electronic", "Rock"]
