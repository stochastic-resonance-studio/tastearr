import httpx
from bs4 import BeautifulSoup
from bs4.element import Tag
from tastearr.schemas import RawAlbum

_UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")


def parse_pitchfork(html: str) -> list[RawAlbum]:
    # Pitchfork entries are '<h2>Artist: <em>Album</em></h2>'. The album lives in
    # the <em>; the artist is the text before it (minus the trailing ':'). Read the
    # element structure rather than string-splitting the flattened text, which
    # mis-splits when the album title itself contains a colon ("Act II: The
    # Patents…") and glues on trailing badges rendered outside the <em> ("… EP").
    soup = BeautifulSoup(html, "lxml")
    out: list[RawAlbum] = []
    for h2 in soup.select("h2"):
        em = h2.find("em")
        if not em:
            continue                      # section headers etc. have no album
        album = em.get_text(strip=True)
        artist_parts = []
        for node in h2.contents:
            if node is em:
                break
            artist_parts.append(node.get_text() if isinstance(node, Tag) else str(node))
        artist = "".join(artist_parts).strip().rstrip(":").strip()
        if not artist or not album:
            continue
        out.append(RawAlbum(source="pitchfork", rank=len(out) + 1, artist=artist,
                            album=album, score=None, genres=[]))
    return out


def fetch_pitchfork(year: int, client: httpx.Client) -> list[RawAlbum]:
    url = f"https://pitchfork.com/features/lists-and-guides/best-albums-{year}/"
    r = client.get(url, headers={"User-Agent": _UA}, timeout=30)
    if r.status_code == 404:
        return []
    r.raise_for_status()
    albums = parse_pitchfork(r.text)
    for a in albums:
        a.year = year
    return albums
