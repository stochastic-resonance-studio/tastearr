from tastearr.genre_taxonomy import macro_of, group_genres


def test_macro_of_longest_match_and_overrides():
    assert macro_of("deep house") == "Electronic"
    assert macro_of("techno") == "Electronic"
    assert macro_of("conscious hip hop jazz rap") == "Hip Hop"
    assert macro_of("hardcore hip hop") == "Hip Hop"   # 'hardcore' not a Punk keyword
    assert macro_of("jazz rap") == "Hip Hop"           # explicit override beats 'jazz'
    assert macro_of("post-punk") == "Punk"
    assert macro_of("indie rock") == "Rock"
    assert macro_of("k-pop") == "Pop"
    assert macro_of("dark ambient") == "Ambient"
    assert macro_of("zzz not a genre") == "Other"


def test_macro_of_casefold():
    assert macro_of("TECHNO") == "Electronic"


def test_macro_of_expanded_keywords():
    # newly-mapped genres that used to fall into "Other"
    assert macro_of("Neo-Psychedelia") == "Rock"
    assert macro_of("New Wave") == "Rock"
    assert macro_of("Dark Wave") == "Rock"
    assert macro_of("Slowcore") == "Rock"
    assert macro_of("Avant-Prog") == "Rock"
    assert macro_of("Dance") == "Electronic"
    assert macro_of("Indietronica") == "Electronic"
    assert macro_of("Industrial") == "Electronic"
    assert macro_of("Post-Industrial") == "Electronic"
    assert macro_of("Jungle") == "Electronic"
    assert macro_of("Post-Bop") == "Jazz"
    assert macro_of("Free Improvisation") == "Jazz"
    assert macro_of("Minimalism") == "Classical"
    assert macro_of("Neoclassicism") == "Classical"
    assert macro_of("Post-Hardcore") == "Punk"
    assert macro_of("Mathcore") == "Metal"
    assert macro_of("Horrorcore") == "Hip Hop"
    assert macro_of("Sound Collage") == "Experimental"


def test_macro_of_expansion_collisions():
    # longer/override keywords must still win over the new shorter ones
    assert macro_of("Progressive House") == "Electronic"   # 'house' > 'prog'
    assert macro_of("Industrial Hip Hop") == "Hip Hop"     # override > 'industrial'
    assert macro_of("Industrial Metal") == "Metal"         # override > 'industrial'
    assert macro_of("Minimal Wave") == "Rock"              # 'minimal wave', not 'minimalism'
    assert macro_of("Dancehall") == "Reggae/Dub"           # 'dancehall' > 'dance'
    assert macro_of("Psybient") == "Electronic"            # 'psybient' > 'psych'


def test_group_genres_order_and_other_last():
    groups = group_genres(["Techno", "boom bap", "zzz-unknown", "ambient", "Electronic"])
    assert [g["macro"] for g in groups] == ["Electronic", "Hip Hop", "Ambient", "Other"]
    elec = next(g for g in groups if g["macro"] == "Electronic")
    assert elec["genres"] == ["Electronic", "Techno"]   # sorted casefold
