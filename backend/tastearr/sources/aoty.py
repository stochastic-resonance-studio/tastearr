import httpx
from bs4 import BeautifulSoup
from tastearr.clients.flaresolverr import fetch_html
from tastearr.normalize import split_artist_album
from tastearr.schemas import RawAlbum


def parse_aoty(html: str) -> list[RawAlbum]:
    soup = BeautifulSoup(html, "lxml")
    out: list[RawAlbum] = []
    for row in soup.select(".albumListRow"):
        title_a = row.select_one("h2.albumListTitle a")
        if not title_a:
            continue
        artist, album = split_artist_album(title_a.get_text(strip=True), " - ")

        href = title_a.get("href") or ""
        detail_url = ("https://www.albumoftheyear.org" + href) if href.startswith("/") else (href or None)

        # Parse rank with fallback to positional index if missing or malformed
        rank_el = row.select_one(".albumListRank")
        rank = len(out) + 1
        if rank_el:
            try:
                rank = int(rank_el.get_text(strip=True))
            except ValueError:
                rank = len(out) + 1

        # Parse score with fallback to None if missing or malformed
        score_el = row.select_one(".scoreValue")
        score = None
        if score_el:
            try:
                score = float(score_el.get_text(strip=True))
            except ValueError:
                score = None

        genre_el = row.select_one(".albumListGenre")
        genres = [g.strip() for g in genre_el.get_text().split(",")] if genre_el else []
        genres = [g for g in genres if g]
        out.append(RawAlbum(source="aoty", rank=rank, artist=artist,
                            album=album, score=score, genres=genres,
                            detail_url=detail_url))
    return out


def fetch_aoty(year: int, flaresolverr_url: str, client: httpx.Client,
               list_type: str = "critic") -> list[RawAlbum]:
    slug = "6-highest-rated" if list_type == "critic" else "user-highest-rated"
    url = f"https://www.albumoftheyear.org/ratings/{slug}/{year}/1"  # no trailing slash
    albums = parse_aoty(fetch_html(url, flaresolverr_url, client))
    for a in albums:
        a.year = year
    return albums
