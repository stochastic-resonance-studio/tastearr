from sqlmodel import Session, select

from tastearr.clients.lidarr import LidarrArtist
from tastearr.genre_taxonomy import macro_of
from tastearr.models import GenrePreference

_EXACT = {"pop"}  # tokens matched exactly, not as substrings
_TIERS = {"love", "neutral", "block"}
MACRO_KEY_PREFIX = "macro:"


def build_profile(artists: list[LidarrArtist]) -> dict[str, int]:
    weights: dict[str, int] = {}
    for a in artists:
        for g in a.genres:
            weights[g] = weights.get(g, 0) + 1
    return weights


def is_excluded(genre: str, excludes: list[str]) -> bool:
    g = genre.casefold().strip()
    for ex in excludes:
        e = ex.casefold().strip()
        if not e:
            continue
        if e in _EXACT:
            if g == e:
                return True
        elif e in g:
            return True
    return False


def _norm(g: str) -> str:
    return g.casefold().strip()


LOVE_BONUS_DEFAULT = 25


def love_bonus_from_config(cfg: dict) -> int:
    """Parse the love_bonus config value, falling back to the default on any
    missing/blank/non-numeric value (the Settings field is a free text input)."""
    try:
        return int(cfg.get("love_bonus", LOVE_BONUS_DEFAULT) or LOVE_BONUS_DEFAULT)
    except (ValueError, TypeError):
        return LOVE_BONUS_DEFAULT


def score_suggestion(genres: list[str], weights: dict[str, int],
                     genre_prefs: dict[str, str], macro_prefs: dict[str, str],
                     love_bonus: int = LOVE_BONUS_DEFAULT) -> tuple[float, bool]:
    blocked = False
    score = 0.0
    for g in genres:
        w = float(weights.get(g, 0))          # weight keyed by raw genre, as today
        tier = effective_tier(g, genre_prefs, macro_prefs)
        if tier == "block":
            blocked = True
            continue                           # blocked genre contributes nothing
        if tier == "love":
            score += w + love_bonus
        else:
            score += w
    compatible = (not blocked) and score > 0
    return score, compatible


def load_genre_prefs(session: Session) -> dict[str, str]:
    return {row.genre: row.tier for row in session.exec(select(GenrePreference)).all()
            if not row.genre.startswith(MACRO_KEY_PREFIX)}


def set_genre_tier(session: Session, genre: str, tier: str) -> str:
    if tier not in _TIERS:
        raise ValueError(f"invalid tier: {tier!r}")
    key = _norm(genre)
    row = session.get(GenrePreference, key)
    if tier == "neutral":
        if row:
            session.delete(row)
            session.commit()
        return "neutral"
    if row:
        row.tier = tier
    else:
        row = GenrePreference(genre=key, tier=tier)
    session.add(row)
    session.commit()
    return tier


def load_macro_prefs(session: Session) -> dict[str, str]:
    return {row.genre[len(MACRO_KEY_PREFIX):]: row.tier
            for row in session.exec(select(GenrePreference)).all()
            if row.genre.startswith(MACRO_KEY_PREFIX)}


def set_macro_tier(session: Session, macro: str, tier: str) -> str:
    if tier not in _TIERS:
        raise ValueError(f"invalid tier: {tier!r}")
    key = MACRO_KEY_PREFIX + macro.casefold().strip()
    row = session.get(GenrePreference, key)
    if tier == "neutral":
        if row:
            session.delete(row)
            session.commit()
        return "neutral"
    if row:
        row.tier = tier
    else:
        row = GenrePreference(genre=key, tier=tier)
    session.add(row)
    session.commit()
    return tier


def effective_tier(genre: str, genre_prefs: dict[str, str],
                   macro_prefs: dict[str, str]) -> str:
    return (genre_prefs.get(_norm(genre))
            or macro_prefs.get(macro_of(genre).casefold())
            or "neutral")


def build_taste(artists: list[LidarrArtist], album_years: list[int],
                genre_prefs: dict[str, str], macro_prefs: dict[str, str],
                top_n: int = 25) -> dict:
    weights = build_profile(artists)
    # normalized -> original-cased genre, so loved/blocked display real casing when known
    display = {_norm(g): g for g in weights}

    sorted_g = sorted(weights.items(), key=lambda kv: (-kv[1], kv[0]))
    max_w = sorted_g[0][1] if sorted_g else 0
    total_w = sum(weights.values())
    top_genres = [{"genre": g, "weight": w,
                   "share": round(w / max_w, 3) if max_w else 0.0,
                   "tier": effective_tier(g, genre_prefs, macro_prefs)} for g, w in sorted_g[:top_n]]

    top_artists = [{"name": a.artist_name, "album_count": a.album_count}
                   for a in sorted(artists, key=lambda a: (-a.album_count, a.artist_name))[:12]]

    era_counts: dict[int, int] = {}
    for y in album_years:
        d = (y // 10) * 10
        era_counts[d] = era_counts.get(d, 0) + 1
    eras = [{"decade": d, "count": era_counts[d]} for d in sorted(era_counts)]

    def _for(tier):
        return sorted(([{"genre": display.get(k, k), "weight": weights.get(display.get(k, k), 0)}
                        for k, t in genre_prefs.items() if t == tier]),
                      key=lambda x: (-x["weight"], x["genre"]))
    loved, blocked = _for("love"), _for("block")

    if total_w and weights:
        top_share = sorted_g[0][1] / total_w
        eclecticness = round(1 - top_share, 2)
        label = "Focused" if eclecticness < 0.5 else ("Varied" if eclecticness < 0.8 else "Eclectic")
    else:
        eclecticness = 0.0
        label = ""
    names = [g for g, _ in sorted_g]
    if not names:
        headline = ""
    elif len(names) == 1:
        headline = f"{label} · 1 genre"
    else:
        headline = f"{label} · {len(weights)} genres · leans {names[0]} & {names[1]}"

    recent = [{"name": a.artist_name, "added": a.added}
              for a in sorted((a for a in artists if a.added), key=lambda a: a.added, reverse=True)[:8]]

    buckets: dict[str, list[tuple[str, int]]] = {}
    for g, w in weights.items():
        buckets.setdefault(macro_of(g), []).append((g, w))
    macro_weight = {m: sum(w for _, w in gs) for m, gs in buckets.items()}
    max_mw = max(macro_weight.values(), default=0)
    max_cw = max(weights.values(), default=0)
    non_other = sorted((m for m in buckets if m != "Other"),
                       key=lambda m: (-macro_weight[m], m))
    macro_order = non_other + (["Other"] if "Other" in buckets else [])
    macro_groups = []
    for m in macro_order:
        gs = sorted(buckets[m], key=lambda x: (-x[1], x[0]))
        children = [{"genre": g, "weight": w,
                     "share": round(w / max_cw, 3) if max_cw else 0.0,
                     "tier": effective_tier(g, genre_prefs, macro_prefs),
                     "explicit": _norm(g) in genre_prefs}
                    for g, w in gs]
        macro_groups.append({"macro": m, "weight": macro_weight[m],
                             "share": round(macro_weight[m] / max_mw, 3) if max_mw else 0.0,
                             "tier": macro_prefs.get(m.casefold(), "neutral"),
                             "genres": children})

    return {"total_artists": len(artists), "total_albums": sum(a.album_count for a in artists),
            "total_genres": len(weights), "top_genres": top_genres, "top_artists": top_artists,
            "eras": eras, "summary": {"headline": headline, "eclecticness": eclecticness, "label": label},
            "loved": loved, "blocked": blocked, "recent": recent, "macro_groups": macro_groups}


GENRE_PREFS_SEEDED_KEY = "genre_prefs_seeded"


def seed_genre_prefs_from_excludes(session: Session, excludes: list[str]) -> int:
    """One-time-ever: block every distinct genre seen in existing suggestions/album
    detail that the legacy is_excluded() rule matched. Guarded by a persistent
    AppSetting sentinel so it runs exactly once, even if all tiers are later cleared."""
    from tastearr.models import Suggestion, AlbumDetail, AppSetting  # local import avoids cycles
    if session.get(AppSetting, GENRE_PREFS_SEEDED_KEY) is not None:
        return 0
    seeded = 0
    if any(e.strip() for e in excludes):
        genres: set[str] = set()
        for row in session.exec(select(Suggestion)).all():
            genres.update(row.genres or [])
        for row in session.exec(select(AlbumDetail)).all():
            genres.update(row.album_genres or [])
        for g in genres:
            if is_excluded(g, excludes):
                set_genre_tier(session, g, "block")
                seeded += 1
    session.add(AppSetting(key=GENRE_PREFS_SEEDED_KEY, value="1"))
    session.commit()
    return seeded
