import pytest
from fastapi.testclient import TestClient
from sqlmodel import SQLModel, Session, create_engine, select
from sqlalchemy.pool import StaticPool
from tastearr.main import app
from tastearr.db import get_session
from tastearr.models import UnmatchedItem
from tastearr.schemas import Enrichment, EnrichTrack, MBUrlMatch, MBResolution


@pytest.fixture(autouse=True)
def _no_network_enrich(monkeypatch):
    # seed() calls enrich_album unconditionally; default to no match so the
    # suite never hits the network. Tests that need a match override this.
    monkeypatch.setattr("tastearr.routers.missing.enrich_album", lambda a, b, **kw: None)


class _StubMB:
    # No-op MusicBrainzClient: URL probe and name-search both miss. Keeps the
    # suite off the network; existence tests override with their own fake.
    def __init__(self, *a, **k):
        pass

    def find_by_url(self, urls):
        return None

    def resolve_best(self, artist, album, extra_artists=()):
        return None


@pytest.fixture(autouse=True)
def _no_network_mb(monkeypatch):
    monkeypatch.setattr("tastearr.routers.missing.MusicBrainzClient", _StubMB)


@pytest.fixture(autouse=True)
def _no_network_discogs_lookup(monkeypatch):
    # seed() calls discogs_lookup unconditionally; default to no hit. Tests that
    # exercise the raw-lookup path override this.
    monkeypatch.setattr("tastearr.routers.missing.discogs_lookup", lambda *a, **k: None)


@pytest.fixture
def client():
    eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(eng)
    def _override():
        with Session(eng) as s:
            yield s
    app.dependency_overrides[get_session] = _override
    yield TestClient(app), eng
    app.dependency_overrides.clear()


def _seed_row(eng, **kw):
    defaults = dict(artist_key="ghost artist", album_key="ghost album",
                    artist_name="Ghost Artist", album_name="Ghost Album",
                    year=2025, sources=["aoty"], source_details=[], reason="no_result")
    defaults.update(kw)
    with Session(eng) as s:
        row = UnmatchedItem(**defaults)
        s.add(row)
        s.commit()
        s.refresh(row)
        return row.id


def test_list_defaults_to_pending(client):
    c, eng = client
    _seed_row(eng)
    _seed_row(eng, artist_key="k2", album_key="a2", state="ignored")
    rows = c.get("/api/missing").json()
    assert len(rows) == 1 and rows[0]["artist_name"] == "Ghost Artist"


def test_list_sort_year_orders_newest_first(client):
    # Missing items aren't on MusicBrainz, so year is the finest release signal
    # they carry. sort=year must put the newest release year first.
    c, eng = client
    _seed_row(eng, artist_key="k1", album_key="a1", album_name="Old", year=2019)
    _seed_row(eng, artist_key="k2", album_key="a2", album_name="New", year=2025)
    _seed_row(eng, artist_key="k3", album_key="a3", album_name="Mid", year=2022)
    rows = c.get("/api/missing?sort=year").json()
    assert [r["year"] for r in rows] == [2025, 2022, 2019]


def test_seed_endpoint_returns_post_form(client):
    c, eng = client
    rid = _seed_row(eng, artist_name="Boygenius", album_name="The Record", year=2023)
    body = c.get(f"/api/missing/{rid}/seed").json()
    # POST form the client submits to the release editor
    assert body["action"] == "https://musicbrainz.org/release/add"
    assert body["fields"]["name"] == "The Record"
    assert body["fields"]["artist_credit.names.0.name"] == "Boygenius"
    assert body["fields"]["events.0.date.year"] == "2023"
    # GET url kept for reference/fallback
    assert "musicbrainz.org/release/add" in body["url"]


def test_submit_action_transitions_state(client):
    c, eng = client
    rid = _seed_row(eng)
    body = c.post(f"/api/missing/{rid}/submit").json()
    assert body["state"] == "submitted"
    with Session(eng) as s:
        assert s.get(UnmatchedItem, rid).submitted_at is not None


def test_ignore_and_reset(client):
    c, eng = client
    rid = _seed_row(eng)
    assert c.post(f"/api/missing/{rid}/ignore").json()["state"] == "ignored"
    assert c.post(f"/api/missing/{rid}/reset").json()["state"] == "pending"


def test_bad_action_is_400(client):
    c, eng = client
    rid = _seed_row(eng)
    assert c.post(f"/api/missing/{rid}/frobnicate").status_code == 400


def test_stats_includes_unmatched(client):
    c, eng = client
    _seed_row(eng)
    _seed_row(eng, artist_key="k3", album_key="a3", state="resolved")
    stats = c.get("/api/stats").json()
    assert stats["unmatched"] == 1   # only pending counts


def test_seed_includes_enrichment_when_matched(client, monkeypatch):
    c, eng = client
    rid = _seed_row(eng, artist_name="Boygenius", album_name="The Record", year=2023)
    fake = Enrichment(source="itunes", artist="Boygenius", album="The Record",
                      cover_url="http://x/art.jpg",
                      tracks=[EnrichTrack(position=1, title="$20", length_ms=200000)])
    monkeypatch.setattr("tastearr.routers.missing.enrich_album", lambda a, b, **kw: fake)
    body = c.get(f"/api/missing/{rid}/seed").json()
    assert body["enrichment"]["matched"] is True
    assert body["enrichment"]["source"] == "itunes"
    assert body["enrichment"]["cover_url"] == "http://x/art.jpg"
    assert body["fields"]["mediums.0.track.0.name"] == "$20"


def test_seed_reports_unmatched_when_no_enrichment(client, monkeypatch):
    c, eng = client
    rid = _seed_row(eng, artist_name="Obscure", album_name="Nowhere")
    monkeypatch.setattr("tastearr.routers.missing.enrich_album", lambda a, b, **kw: None)
    body = c.get(f"/api/missing/{rid}/seed").json()
    assert body["enrichment"]["matched"] is False
    assert not any(k.startswith("mediums.") for k in body["fields"])


def test_seed_passes_discogs_token_from_config(client, monkeypatch):
    c, eng = client
    rid = _seed_row(eng, artist_name="Boygenius", album_name="The Record")
    seen = {}
    def fake_enrich(a, b, **kw):
        seen["token"] = kw.get("discogs_token")
        return None
    monkeypatch.setattr("tastearr.routers.missing.enrich_album", fake_enrich)
    monkeypatch.setattr("tastearr.routers.missing.settings_service.get_config",
                        lambda session: {"discogs_token": "TKN"})
    c.get(f"/api/missing/{rid}/seed")
    assert seen["token"] == "TKN"


def test_seed_detects_existing_mb_and_auto_resolves(client, monkeypatch):
    c, eng = client
    rid = _seed_row(eng, artist_name="Boygenius", album_name="The Record")
    enr = Enrichment(source="discogs", artist="Boygenius", album="The Record",
                     tracks=[EnrichTrack(position=1, title="$20", length_ms=200000)],
                     discogs_release_id=42, discogs_master_id=777)
    monkeypatch.setattr("tastearr.routers.missing.enrich_album", lambda a, b, **kw: enr)
    monkeypatch.setattr("tastearr.routers.missing.MusicBrainzClient",
                        lambda *a, **k: type("M", (), {"find_by_url": lambda self, urls:
                            MBUrlMatch(mbid="rg-1", entity="release-group",
                                       source_url="https://www.discogs.com/master/777",
                                       mb_url="https://musicbrainz.org/release-group/rg-1")})())
    body = c.get(f"/api/missing/{rid}/seed").json()
    assert body["existing_mb"]["mbid"] == "rg-1"
    assert body["existing_mb"]["url"] == "https://musicbrainz.org/release-group/rg-1"
    with Session(eng) as s:
        row = s.get(UnmatchedItem, rid)
        assert row.state == "resolved" and row.resolved_mbid == "rg-1"


def test_seed_no_existing_mb_returns_seed_and_stays_pending(client, monkeypatch):
    c, eng = client
    rid = _seed_row(eng, artist_name="Obscure", album_name="Nowhere")
    monkeypatch.setattr("tastearr.routers.missing.enrich_album", lambda a, b, **kw: None)
    body = c.get(f"/api/missing/{rid}/seed").json()
    assert body["existing_mb"] is None
    assert "fields" in body and body["action"]
    with Session(eng) as s:
        assert s.get(UnmatchedItem, rid).state == "pending"


def test_seed_subset_match_resolves_when_mb_title_agrees(client, monkeypatch):
    # A loose (subset) Discogs match now DOES drive the existence probe, because the
    # MB /ws/2/url round-trip is an independent, exact Discogs<->MB link. It is
    # trusted only when the MB record's title loosely agrees with the scraped album.
    c, eng = client
    rid = _seed_row(eng, artist_name="God's Pee", album_name="'Allelujah! Don't Bend! Ascend!")
    enr = Enrichment(source="discogs", artist="Godspeed You Black Emperor!",
                     album="'Allelujah! Don't Bend Ascend",
                     tracks=[EnrichTrack(position=1, title="Mladic", length_ms=1000)],
                     discogs_release_id=3944171, discogs_via_subset=True)
    monkeypatch.setattr("tastearr.routers.missing.enrich_album", lambda a, b, **kw: enr)
    monkeypatch.setattr("tastearr.routers.missing.MusicBrainzClient",
                        lambda *a, **k: type("M", (), {"find_by_url": lambda self, urls:
                            MBUrlMatch(mbid="rel-7", entity="release",
                                       source_url="https://www.discogs.com/release/3944171",
                                       mb_url="https://musicbrainz.org/release/rel-7",
                                       title="'Allelujah! Don't Bend! Ascend!")})())
    body = c.get(f"/api/missing/{rid}/seed").json()
    assert body["existing_mb"]["mbid"] == "rel-7"
    with Session(eng) as s:
        assert s.get(UnmatchedItem, rid).state == "resolved"


def test_seed_subset_match_ignored_when_mb_title_disagrees(client, monkeypatch):
    # Loose Discogs match whose MB record is a different album — the title guard
    # rejects it, so we fall through to showing the create form (no false resolve).
    c, eng = client
    rid = _seed_row(eng, artist_name="x", album_name="The Record")
    enr = Enrichment(source="discogs", artist="x", album="y",
                     tracks=[EnrichTrack(position=1, title="t", length_ms=1000)],
                     discogs_release_id=42, discogs_via_subset=True)
    monkeypatch.setattr("tastearr.routers.missing.enrich_album", lambda a, b, **kw: enr)
    monkeypatch.setattr("tastearr.routers.missing.MusicBrainzClient",
                        lambda *a, **k: type("M", (), {"find_by_url": lambda self, urls:
                            MBUrlMatch(mbid="rg-wrong", entity="release-group",
                                       source_url="https://www.discogs.com/release/42",
                                       mb_url="https://musicbrainz.org/release-group/rg-wrong",
                                       title="A Completely Different Album")})())
    body = c.get(f"/api/missing/{rid}/seed").json()
    assert body["existing_mb"] is None
    with Session(eng) as s:
        assert s.get(UnmatchedItem, rid).state == "pending"


def test_seed_existence_check_resilient_to_mb_error(client, monkeypatch):
    c, eng = client
    rid = _seed_row(eng, artist_name="Boygenius", album_name="The Record")
    enr = Enrichment(source="discogs", artist="Boygenius", album="The Record",
                     tracks=[EnrichTrack(position=1, title="$20", length_ms=200000)],
                     discogs_release_id=42, discogs_master_id=777)
    monkeypatch.setattr("tastearr.routers.missing.enrich_album", lambda a, b, **kw: enr)
    class Boom:
        def find_by_url(self, urls):
            raise RuntimeError("MB down")
    monkeypatch.setattr("tastearr.routers.missing.MusicBrainzClient", lambda *a, **k: Boom())
    body = c.get(f"/api/missing/{rid}/seed").json()
    assert body["existing_mb"] is None and "fields" in body
    with Session(eng) as s:
        assert s.get(UnmatchedItem, rid).state == "pending"


def test_seed_finds_existing_via_source_page_links(client, monkeypatch):
    c, eng = client
    rid = _seed_row(eng, artist_name="Obscure", album_name="Nowhere")
    with Session(eng) as s:
        row = s.get(UnmatchedItem, rid); row.detail_url = "https://src/detail"; s.add(row); s.commit()
    # no discogs enrichment -> Part B skipped; source-page links carry a bandcamp url
    monkeypatch.setattr("tastearr.routers.missing.enrich_album", lambda a, b, **kw: None)
    monkeypatch.setattr("tastearr.routers.missing.fetch_page_links",
                        lambda *a, **k: ["https://x.bandcamp.com/album/y"])
    monkeypatch.setattr("tastearr.routers.missing.MusicBrainzClient",
                        lambda *a, **k: type("M", (), {"find_by_url": lambda self, urls:
                            MBUrlMatch(mbid="rg-9", entity="release-group",
                                       source_url="https://x.bandcamp.com/album/y",
                                       mb_url="https://musicbrainz.org/release-group/rg-9")})())
    body = c.get(f"/api/missing/{rid}/seed").json()
    assert body["existing_mb"]["mbid"] == "rg-9"
    with Session(eng) as s:
        assert s.get(UnmatchedItem, rid).state == "resolved"


def test_seed_second_pass_skipped_without_detail_url(client, monkeypatch):
    c, eng = client
    rid = _seed_row(eng, artist_name="Obscure", album_name="Nowhere")  # detail_url None
    monkeypatch.setattr("tastearr.routers.missing.enrich_album", lambda a, b, **kw: None)
    def boom(*a, **k):
        raise AssertionError("must not fetch links without a detail_url")
    monkeypatch.setattr("tastearr.routers.missing.fetch_page_links", boom)
    body = c.get(f"/api/missing/{rid}/seed").json()
    assert body["existing_mb"] is None


def _mb_resolve_best(res):
    # Fake MusicBrainzClient whose URL probe misses but name-search returns `res`.
    return lambda *a, **k: type("M", (), {
        "find_by_url": lambda self, urls: None,
        "resolve_best": lambda self, artist, album, extra_artists=(): res,
    })()


def test_seed_name_search_auto_resolves_on_high_confidence(client, monkeypatch):
    # Album is on MB but has no external-URL relationship (Love in Exile). The URL
    # probe misses; a high-confidence name search resolves it.
    c, eng = client
    rid = _seed_row(eng, artist_name="Arooj Aftab / Vijay Iyer / Shahzad Ismaily",
                    album_name="Love in Exile")
    res = MBResolution(artist_mbid="art", artist_name="Arooj Aftab",
                       album_mbid="rg-love", confidence="high", mb_score=100)
    monkeypatch.setattr("tastearr.routers.missing.MusicBrainzClient", _mb_resolve_best(res))
    body = c.get(f"/api/missing/{rid}/seed").json()
    assert body["existing_mb"]["mbid"] == "rg-love"
    assert body["existing_mb"]["url"] == "https://musicbrainz.org/release-group/rg-love"
    assert body["possible_mb"] is None
    with Session(eng) as s:
        row = s.get(UnmatchedItem, rid)
        assert row.state == "resolved" and row.resolved_mbid == "rg-love"


def test_seed_name_search_fuzzy_is_surfaced_as_hint_not_resolved(client, monkeypatch):
    # A fuzzy name match is a hint only: surfaced as possible_mb, NOT auto-resolved.
    c, eng = client
    rid = _seed_row(eng, artist_name="Some Trio", album_name="Some Album")
    res = MBResolution(artist_mbid="art", artist_name="Some Artist",
                       album_mbid="rg-maybe", confidence="fuzzy", mb_score=90)
    monkeypatch.setattr("tastearr.routers.missing.MusicBrainzClient", _mb_resolve_best(res))
    body = c.get(f"/api/missing/{rid}/seed").json()
    assert body["existing_mb"] is None
    assert body["possible_mb"]["mbid"] == "rg-maybe"
    assert body["possible_mb"]["url"] == "https://musicbrainz.org/release-group/rg-maybe"
    assert body["possible_mb"]["artist_name"] == "Some Artist"
    with Session(eng) as s:
        assert s.get(UnmatchedItem, rid).state == "pending"


def test_seed_name_search_none_leaves_item_pending(client, monkeypatch):
    c, eng = client
    rid = _seed_row(eng, artist_name="Obscure", album_name="Nowhere")
    # default autouse _StubMB returns None from resolve_best
    body = c.get(f"/api/missing/{rid}/seed").json()
    assert body["existing_mb"] is None and body["possible_mb"] is None
    with Session(eng) as s:
        assert s.get(UnmatchedItem, rid).state == "pending"


def test_seed_url_probe_wins_before_name_search(client, monkeypatch):
    # When the exact URL probe already resolves, name search must not override it.
    c, eng = client
    rid = _seed_row(eng, artist_name="Boygenius", album_name="The Record")
    enr = Enrichment(source="discogs", artist="Boygenius", album="The Record",
                     tracks=[EnrichTrack(position=1, title="$20", length_ms=1000)],
                     discogs_release_id=42)
    monkeypatch.setattr("tastearr.routers.missing.enrich_album", lambda a, b, **kw: enr)
    monkeypatch.setattr("tastearr.routers.missing.MusicBrainzClient",
                        lambda *a, **k: type("M", (), {
                            "find_by_url": lambda self, urls: MBUrlMatch(
                                mbid="rg-url", entity="release-group",
                                source_url="https://www.discogs.com/release/42",
                                mb_url="https://musicbrainz.org/release-group/rg-url",
                                title="The Record"),
                            "resolve_best": lambda self, *a, **k: (_ for _ in ()).throw(
                                AssertionError("name search must be skipped when URL probe hits")),
                        })())
    body = c.get(f"/api/missing/{rid}/seed").json()
    assert body["existing_mb"]["mbid"] == "rg-url"
    assert body["possible_mb"] is None


from tastearr.schemas import DiscogsHit


def test_seed_discogs_lookup_url_resolves_when_mb_linked_and_title_agrees(client, monkeypatch):
    # enrich_album finds nothing, but the raw Discogs lookup locates the master;
    # its canonical URL is MB-linked and the MB title agrees -> auto-resolve.
    c, eng = client
    rid = _seed_row(eng, artist_name="God's Pee", album_name="'Allelujah! Don't Bend! Ascend!")
    monkeypatch.setattr("tastearr.routers.missing.discogs_lookup",
                        lambda a, b, **kw: DiscogsHit(kind="master", id=480223,
                            url="https://www.discogs.com/master/480223",
                            artist="Godspeed You! Black Emperor", album="'Allelujah! Don't Bend Ascend"))
    monkeypatch.setattr("tastearr.routers.missing.MusicBrainzClient",
                        lambda *a, **k: type("M", (), {
                            "find_by_url": lambda self, urls: MBUrlMatch(
                                mbid="rg-gp", entity="release-group",
                                source_url="https://www.discogs.com/master/480223",
                                mb_url="https://musicbrainz.org/release-group/rg-gp",
                                title="'Allelujah! Don't Bend! Ascend!"),
                            "resolve_best": lambda self, *a, **k: None,
                        })())
    body = c.get(f"/api/missing/{rid}/seed").json()
    assert body["existing_mb"]["mbid"] == "rg-gp"
    with Session(eng) as s:
        assert s.get(UnmatchedItem, rid).state == "resolved"


def test_seed_discogs_lookup_url_ignored_when_mb_title_disagrees(client, monkeypatch):
    c, eng = client
    rid = _seed_row(eng, artist_name="x", album_name="Some Album")
    monkeypatch.setattr("tastearr.routers.missing.discogs_lookup",
                        lambda a, b, **kw: DiscogsHit(kind="master", id=1,
                            url="https://www.discogs.com/master/1", artist="x", album="Some Album"))
    monkeypatch.setattr("tastearr.routers.missing.MusicBrainzClient",
                        lambda *a, **k: type("M", (), {
                            "find_by_url": lambda self, urls: MBUrlMatch(
                                mbid="rg-wrong", entity="release-group",
                                source_url="https://www.discogs.com/master/1",
                                mb_url="https://musicbrainz.org/release-group/rg-wrong",
                                title="A Totally Different Album"),
                            "resolve_best": lambda self, *a, **k: None,
                        })())
    body = c.get(f"/api/missing/{rid}/seed").json()
    assert body["existing_mb"] is None
    with Session(eng) as s:
        assert s.get(UnmatchedItem, rid).state == "pending"


def test_seed_name_search_uses_clean_discogs_identity(client, monkeypatch):
    # When the raw lookup gives a clean artist/album, the name search runs on THOSE
    # (not the mangled scraped strings), lifting fuzzy hits to high.
    c, eng = client
    rid = _seed_row(eng, artist_name="Jay Electronica:Act II",
                    album_name="The Patents of Nobility (The Turn)")
    monkeypatch.setattr("tastearr.routers.missing.discogs_lookup",
                        lambda a, b, **kw: DiscogsHit(kind="master", id=2111557,
                            url="https://www.discogs.com/master/2111557",
                            artist="Jay Electronica",
                            album="Act II: The Patents of Nobility (The Turn)"))
    seen = {}
    def _mk(*a, **k):
        class M:
            def find_by_url(self, urls):
                return None
            def resolve_best(self, artist, album, extra_artists=()):
                seen["artist"] = artist
                seen["album"] = album
                return MBResolution(artist_mbid="a", artist_name="Jay Electronica",
                                    album_mbid="rg-jay", confidence="high", mb_score=100)
        return M()
    monkeypatch.setattr("tastearr.routers.missing.MusicBrainzClient", _mk)
    body = c.get(f"/api/missing/{rid}/seed").json()
    assert seen["artist"] == "Jay Electronica"
    assert seen["album"] == "Act II: The Patents of Nobility (The Turn)"
    assert body["existing_mb"]["mbid"] == "rg-jay"
