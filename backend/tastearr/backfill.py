from datetime import datetime, timezone


def current_year() -> int:
    return datetime.now(timezone.utc).year


def probe_floor(fetch, start_year: int, *, max_empty: int = 3, hard_floor: int = 1950) -> int:
    """Walk backward from start_year, returning the earliest year with data.

    `fetch(year) -> list`. A fetch that returns a non-empty list marks a hit;
    an empty list or a raised exception counts toward the empty streak. Stops
    after `max_empty` consecutive empty years, or when `hard_floor` is reached.
    """
    floor = start_year
    empty_streak = 0
    year = start_year
    while year >= hard_floor and empty_streak < max_empty:
        try:
            got = fetch(year)
        except Exception:  # noqa: BLE001 — a probe failure is treated as "no data this year"
            got = []
        if got:
            floor = year
            empty_streak = 0
        else:
            empty_streak += 1
        year -= 1
    return floor


def discover_source_years(fetchers: dict, sources: list[str], start_year: int,
                          *, max_empty: int = 3, hard_floor: int = 1950) -> dict[str, list[int]]:
    """For each source with a fetcher, probe its floor and return the descending
    year list [start_year .. floor]."""
    out: dict[str, list[int]] = {}
    for name in sources:
        fetch = fetchers.get(name)
        if not fetch:
            continue
        floor = probe_floor(fetch, start_year, max_empty=max_empty, hard_floor=hard_floor)
        out[name] = list(range(start_year, floor - 1, -1))
    return out
