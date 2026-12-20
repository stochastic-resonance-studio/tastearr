import httpx
from bs4 import BeautifulSoup
from tastearr.schemas import RawAlbum

_UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")


def parse_metacritic(html: str) -> list[RawAlbum]:
    soup = BeautifulSoup(html, "lxml")
    out: list[RawAlbum] = []
    for i, row in enumerate(soup.select(".clamp-summary-wrap"), start=1):
        title = row.select_one("a.title h3")
        artist = row.select_one(".artist")
        score_el = row.select_one(".metascore_w")
        if not title or not artist:
            continue
        artist_text = artist.get_text(strip=True)
        if artist_text.lower().startswith("by "):
            artist_text = artist_text[3:].strip()
        score = float(score_el.get_text(strip=True)) if score_el and \
            score_el.get_text(strip=True).isdigit() else None
        title_a = row.select_one("a.title")
        href = (title_a.get("href") or "") if title_a else ""
        detail_url = ("https://www.metacritic.com" + href) if href.startswith("/") else (href or None)
        out.append(RawAlbum(source="metacritic", rank=i, artist=artist_text,
                            album=title.get_text(strip=True), score=score, genres=[],
                            detail_url=detail_url))
    return out


def fetch_metacritic(year: int, client: httpx.Client) -> list[RawAlbum]:
    url = ("https://www.metacritic.com/browse/albums/score/metascore/year/"
           f"filtered?year_selected={year}&sort=desc&view=detailed")
    r = client.get(url, headers={"User-Agent": _UA}, timeout=30)
    r.raise_for_status()
    albums = parse_metacritic(r.text)
    for a in albums:
        a.year = year
    return albums
