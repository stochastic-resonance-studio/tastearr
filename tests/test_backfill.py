from tastearr.backfill import probe_floor, discover_source_years


def _source(data: dict[int, int]):
    """Return a fetch(year) -> list of `data[year]` dummy items (empty list if absent)."""
    def fetch(year: int):
        return [object()] * data.get(year, 0)
    return fetch


def test_probe_floor_walks_back_to_earliest_nonempty():
    # data present 2026..2001, nothing before
    fetch = _source({y: 5 for y in range(2001, 2027)})
    assert probe_floor(fetch, 2026) == 2001


def test_probe_floor_stops_after_consecutive_empty_years():
    # only 2026 has data; 2025, 2024, 2023 empty -> stop, floor is 2026
    fetch = _source({2026: 5})
    assert probe_floor(fetch, 2026, max_empty=3) == 2026


def test_probe_floor_single_gap_year_does_not_stop_walk():
    # gap at 2024 only; data continues at 2023..2020
    fetch = _source({2026: 5, 2025: 5, 2023: 5, 2022: 5, 2021: 5, 2020: 5})
    assert probe_floor(fetch, 2026, max_empty=3) == 2020


def test_probe_floor_respects_hard_floor():
    # every year has data -> never hits empty streak; must stop at hard_floor
    fetch = _source({y: 1 for y in range(0, 2027)})
    assert probe_floor(fetch, 2026, hard_floor=2000) == 2000


def test_probe_floor_treats_fetch_exception_as_empty():
    def fetch(year: int):
        if year >= 2024:
            return [object()]
        raise RuntimeError("down")
    assert probe_floor(fetch, 2026, max_empty=3) == 2024


def test_discover_source_years_builds_descending_ranges_per_source():
    fetchers = {
        "aoty": _source({y: 3 for y in range(2003, 2027)}),
        "pitchfork": _source({y: 3 for y in range(2010, 2027)}),
    }
    out = discover_source_years(fetchers, ["aoty", "pitchfork"], 2026)
    assert out["aoty"][0] == 2026 and out["aoty"][-1] == 2003
    assert out["pitchfork"][0] == 2026 and out["pitchfork"][-1] == 2010
    # descending
    assert out["aoty"] == sorted(out["aoty"], reverse=True)


def test_discover_source_years_skips_unknown_source():
    out = discover_source_years({"aoty": _source({2026: 1})}, ["aoty", "nope"], 2026)
    assert "nope" not in out
