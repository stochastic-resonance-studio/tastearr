import re
import unicodedata

_EDITION_KEYWORDS = re.compile(
    r"\b(?:deluxe|remaster(?:ed)?|edition|expanded|anniversary|bonus|version|reissue)\b",
    re.IGNORECASE,
)
_TRAILING_GROUP = re.compile(r"\s*(?:\(([^()]*)\)|\[([^\[\]]*)\])\s*$")

# Character folds applied after NFKD, before casefold. Two groups:
#  - typographic look-alikes for the ASCII "x" collab joiner ("Chloe × Halle");
#  - Nordic/Slavic Latin letters that NFKD does NOT decompose to ASCII (ø, æ, ł,
#    đ, ð, þ …) but that scrapers/MB spell inconsistently ("Zerø" vs "Zero").
_LOOKALIKES = str.maketrans({
    "×": "x", "✕": "x", "⨯": "x",
    "ø": "o", "Ø": "o", "œ": "oe", "Œ": "oe", "æ": "ae", "Æ": "ae",
    "ł": "l", "Ł": "l", "đ": "d", "Đ": "d", "ð": "d", "Ð": "d",
    "þ": "th", "Þ": "th", "ı": "i", "ĸ": "k", "ŋ": "n", "ß": "ss",
})


def strip_edition(title: str) -> str:
    out = title.strip()
    while True:
        m = _TRAILING_GROUP.search(out)
        if not m:
            break
        inner = m.group(1) if m.group(1) is not None else m.group(2)
        if not _EDITION_KEYWORDS.search(inner):
            break
        out = out[: m.start()].strip()
    return out


def normalize_name(s: str) -> str:
    s = strip_edition(s)
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.translate(_LOOKALIKES)
    s = s.casefold()
    s = re.sub(r"\s+", " ", s).strip()
    return s


def split_artist_album(text: str, sep: str) -> tuple[str, str]:
    idx = text.find(sep)
    if idx == -1:
        return text.strip(), ""
    return text[:idx].strip(), text[idx + len(sep):].strip()
