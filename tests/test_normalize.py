from tastearr.normalize import normalize_name, strip_edition, split_artist_album


def test_normalize_diacritics_and_case():
    assert normalize_name("Björk") == "bjork"
    assert normalize_name("  The   XX ") == "the xx"


def test_normalize_drops_edition():
    assert normalize_name("Album (Deluxe Edition)") == "album"


def test_strip_edition():
    assert strip_edition("Album (Remastered 2024)") == "Album"
    assert strip_edition("Album [Deluxe]") == "Album"
    assert strip_edition("Plain Album") == "Plain Album"


def test_strip_edition_preserves_non_edition_parentheticals():
    assert strip_edition("Purple Rain (Original Motion Picture Soundtrack) (Deluxe Edition)") \
        == "Purple Rain (Original Motion Picture Soundtrack)"
    assert strip_edition("Talking Heads (Live) (Remastered)") == "Talking Heads (Live)"
    assert strip_edition("Album (Deluxe]") == "Album (Deluxe]"  # mismatched brackets untouched


def test_split_first_separator():
    assert split_artist_album("Godspeed You! - F#A#", " - ") == ("Godspeed You!", "F#A#")
    assert split_artist_album("Artist: Album: Sub", ": ") == ("Artist", "Album: Sub")
    assert split_artist_album("NoSeparator", " - ") == ("NoSeparator", "")


def test_normalize_folds_multiplication_sign_to_x():
    # MB stores some collab names with U+00D7 ("Chloe × Halle"); scrapers use ASCII "x".
    assert normalize_name("Chloe × Halle") == normalize_name("Chloe x Halle")
    assert normalize_name("Chloe × Halle") == "chloe x halle"


def test_normalize_folds_nondecomposing_latin_letters():
    # Nordic/Slavic letters NFKD does NOT decompose to ASCII — MB/Discogs and
    # scrapers disagree on them, so fold to a plain-ASCII equivalent.
    assert normalize_name("Zerø Kanada") == "zero kanada"
    assert normalize_name("Dødheimsgard") == "dodheimsgard"
    assert normalize_name("Æther") == "aether"
    assert normalize_name("Sigur Rós") == "sigur ros"   # ó already decomposes
