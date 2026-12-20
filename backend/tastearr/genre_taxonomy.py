"""Curated macro-genre taxonomy. Flat scraper genres have no inherent tree, so we
assign each to a macro by longest-keyword match (most specific wins; dict order
breaks ties). Heuristic and intentionally editable — to override an ambiguous
compound, add its full phrase to the intended macro (a longer match wins)."""

MACROS: dict[str, list[str]] = {
    # Note: a genre is assigned to the macro with the LONGEST matching keyword, so
    # compound overrides (e.g. "industrial hip hop") live in the intended macro and
    # win over shorter substrings ("industrial") elsewhere.
    "Electronic": ["electronic", "techno", "house", "trance", "edm", "idm",
                   "dubstep", "drum and bass", "dnb", "breakbeat", "electro",
                   "synth", "downtempo", "trip hop", "big beat", "uk garage",
                   "2-step", "rave", "hardstyle", "glitch", "vaporwave",
                   "future bass", "dance", "club", "indietronica", "electronica",
                   "jungle", "breaks", "breakcore", "chillwave", "future garage",
                   "leftfield", "wonky", "amapiano", "gabber", "ebm", "eurodance",
                   "deep tech", "hard drum", "berlin school", "illbient", "psybient",
                   "digital hardcore", "industrial", "bassline", "chiptune"],
    "Hip Hop":    ["hip hop", "hip-hop", "rap", "trap", "boom bap", "g-funk",
                   "grime", "drill", "turntablism", "jazz rap", "horrorcore",
                   "industrial hip hop"],
    "Rock":       ["rock", "grunge", "shoegaze", "britpop", "psychedelic",
                   "post-rock", "math rock", "krautrock", "psychedelia", "psych",
                   "prog", "new wave", "dark wave", "darkwave", "coldwave",
                   "cold wave", "minimal wave", "ethereal wave", "new romantic",
                   "slowcore", "gothic", "goth", "surf", "madchester", "c86",
                   "zolo", "heavy psych", "garage psych", "canterbury", "zeuhl",
                   "jam band"],
    "Punk":       ["punk", "emo", "screamo", "no wave", "post-hardcore",
                   "riot grrrl"],
    "Metal":      ["metal", "metalcore", "deathcore", "doom", "grindcore", "djent",
                   "thrash", "mathcore", "blackgaze", "industrial metal"],
    "Pop":        ["pop", "synthpop", "dream pop", "art pop", "k-pop", "j-pop",
                   "hyperpop", "bubblegum", "chamber pop"],
    "Jazz":       ["jazz", "bebop", "swing", "bossa nova", "fusion", "ragtime",
                   "bop", "improvisation", "big band", "third stream"],
    "Folk":       ["folk", "singer-songwriter", "americana", "bluegrass"],
    "Country":    ["country", "honky tonk", "alt-country"],
    "R&B/Soul":   ["r&b", "rnb", "soul", "motown", "neo-soul", "gospel"],
    "Funk/Disco": ["funk", "disco", "boogie", "nu-disco"],
    "Blues":      ["blues", "delta blues", "rhythm and blues"],
    "Classical":  ["classical", "orchestral", "baroque", "opera", "chamber music",
                   "modern classical", "minimalism", "neoclassic"],
    "Ambient":    ["ambient", "drone", "new age"],
    "Experimental": ["experimental", "avant-garde", "noise", "musique concrète",
                     "plunderphonics", "sound collage", "sound art",
                     "field recording", "tape music", "hauntology", "eai",
                     "moogsploitation"],
    "Reggae/Dub": ["reggae", "dub", "ska", "dancehall", "rocksteady", "2 tone",
                   "2-tone"],
    "Latin":      ["latin", "salsa", "reggaeton", "cumbia", "samba", "bachata",
                   "tango", "flamenco"],
    "World":      ["world", "afrobeat", "afropop", "highlife", "celtic", "klezmer",
                   "fado", "qawwali"],
}


def macro_of(genre: str) -> str:
    g = genre.casefold()
    best, best_len = "Other", 0
    for macro, kws in MACROS.items():        # dict order breaks length ties
        for kw in kws:
            if kw in g and len(kw) > best_len:
                best, best_len = macro, len(kw)
    return best


def group_genres(genres) -> list[dict]:
    """Group already display-cased, deduped genres by macro. MACROS order,
    'Other' last, only non-empty groups, child lists sorted case-insensitively."""
    buckets: dict[str, list[str]] = {}
    for g in genres:
        buckets.setdefault(macro_of(g), []).append(g)
    order = [*MACROS.keys(), "Other"]
    return [{"macro": m, "genres": sorted(buckets[m], key=str.casefold)}
            for m in order if m in buckets]
