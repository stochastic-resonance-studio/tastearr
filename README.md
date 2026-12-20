# Tastearr

![Tastearr Discover view](docs/screenshot.jpg)

Tastearr scrapes year-end "best albums" lists from ten music publications
(see [Sources](#sources)), resolves each album's artist to a MusicBrainz ID, diffs the
result against your existing Lidarr library, and scores the leftovers
against your own genre taste (built from the genres of artists you already
own). It exposes a review UI where you approve or ban suggested artists, and
a Lidarr **Custom Import List** JSON feed (`/artists.json`) so approved
artists flow straight into Lidarr.

It does not touch Lidarr directly — it only produces a list of MusicBrainz
artist IDs for Lidarr's own import-list mechanism to consume.

## Quickstart

```bash
cp .env.example .env
# edit .env: set MUSICBRAINZ_CONTACT, APP_PASSWORD, and LIDARR_URL/LIDARR_API_KEY
# (or leave Lidarr settings blank and fill them in from the UI later)
docker compose up
```

### Prebuilt image (no clone)

Multi-arch images (`linux/amd64`, `linux/arm64`) are published to
`ghcr.io/stochastic-resonance-studio/tastearr` on every release: `latest`,
`X.Y.Z` and `X.Y` tags.

```bash
mkdir tastearr && cd tastearr
curl -fsSL -o .env https://raw.githubusercontent.com/stochastic-resonance-studio/tastearr/main/.env.example
# edit .env as above
```

Save this as `docker-compose.yml` next to `.env`, then `docker compose up -d`:

```yaml
services:
  tastearr:
    image: ghcr.io/stochastic-resonance-studio/tastearr:latest
    ports:
      - "8000:8000"
    env_file: .env
    extra_hosts:
      - "host.docker.internal:host-gateway"
    volumes:
      - tastearr-data:/data
    depends_on:
      - flaresolverr
    restart: unless-stopped

  flaresolverr:
    image: ghcr.io/flaresolverr/flaresolverr:v3.5.2
    environment:
      LOG_LEVEL: info
    restart: unless-stopped

volumes:
  tastearr-data:
```

Pin a version (e.g. `:0.1.0`) instead of `latest` if you want upgrades to be
explicit; `docker compose pull && docker compose up -d` upgrades.

Then:

1. Open http://localhost:8000.
2. Go to **Settings**, enter your Lidarr URL and API key, click
   **Test connection**.
3. Click **Refresh** (top right) to run a scrape → MusicBrainz resolve →
   Lidarr diff → score pass. This can take a while the first time because of
   the MusicBrainz rate limit (see below).
4. Review the suggestions table: **approve** artists you want, **ban** ones
   you never want to see again.
5. In Lidarr, add a **Custom Import List** pointing at Tastearr's feed URL
   (see below). Lidarr will periodically pull the approved-artist list and
   import/monitor those artists per your list settings.

### Feed URL

- If Lidarr shares the same Docker Compose network as Tastearr:
  `http://tastearr:8000/artists.json`
- Otherwise (Lidarr elsewhere on your LAN, or Tastearr not run via this
  compose file): `http://<host-ip>:8000/artists.json`

### Lidarr import list settings

In Lidarr, **Settings → Import Lists → Add → Custom Import List**:

| Field | Value |
|---|---|
| Implementation | Custom Import List |
| List URL / Base URL | your feed URL, e.g. `http://tastearr:8000/artists.json` |
| Should Monitor | `None` to start (review what Tastearr suggests before letting Lidarr auto-monitor/search) |

The feed itself needs no authentication — it returns
`[{"MusicBrainzId": "...", "ArtistName": "..."}]` for every currently
approved, non-banned artist.

## Sources

All enabled by default; pick a subset with `SOURCES` or in Settings.

| Name | Publication | Notes |
|---|---|---|
| `aoty` | [Album of the Year](https://www.albumoftheyear.org) | Aggregated critic ranking. Needs FlareSolverr. |
| `metacritic` | [Metacritic](https://www.metacritic.com) | |
| `pitchfork` | [Pitchfork](https://pitchfork.com) | |
| `bandcamp` | [Bandcamp Daily](https://daily.bandcamp.com) | Unranked best-of roundups. |
| `consequence` | [Consequence](https://consequence.net) | |
| `sentireascoltare` | [SentireAscoltare](https://www.sentireascoltare.com) | Italian. Needs FlareSolverr. |
| `ondarock` | [OndaRock](https://www.ondarock.it) | Italian. Only finalized (past) years. |
| `uproxx` | [Uproxx](https://uproxx.com) | Unranked. |
| `lineofbestfit` | [The Line of Best Fit](https://www.thelineofbestfit.com) | |
| `quietus` | [The Quietus](https://thequietus.com) | |

Scrapers depend on each site's markup and can break when a site is
redesigned; a broken source is skipped, never fatal (see below).

## Environment variables

Defaults come from `backend/tastearr/config.py`. Everything in
`.env`/compose `environment:` is a startup default; `lidarr_url`,
`lidarr_api_key`, `flaresolverr_url`, `year_from`, `year_to`, `sources`, `genre_excludes`,
`love_bonus`, `discogs_token`, `refresh_cron`, and `auto_approve` can also be
overridden afterwards from the **Settings** page (stored in the DB, taking
precedence over the env value; a new schedule applies immediately).

| Variable | Default | Notes |
|---|---|---|
| `LIDARR_URL` | `""` | Your Lidarr base URL, e.g. `http://lidarr:8686`. Can also be set later in Settings. |
| `LIDARR_API_KEY` | `""` | Lidarr API key. Can also be set later in Settings. |
| `FLARESOLVERR_URL` | `http://flaresolverr:8191` | FlareSolverr instance used to get past Cloudflare (AOTY, SentireAscoltare). Bundled by default in `docker-compose.yml`. |
| `YEAR_FROM` | `2025` | First year of the scrape range (inclusive). |
| `YEAR_TO` | `2026` | Last year of the scrape range (inclusive). |
| `SOURCES` | all ten | Comma-separated list of [sources](#sources) to scrape. |
| `GENRE_EXCLUDES` | `Pop,Hip Hop,Rap,Trap` | Genres hard-excluded from scoring/matching regardless of your taste profile. |
| `LOVE_BONUS` | `25` | Score added to a suggestion per genre you marked as loved. |
| `DISCOGS_TOKEN` | `""` | Optional Discogs personal access token; raises the Discogs rate limit for album enrichment. |
| `DB_PATH` | `/data/tastearr.db` | SQLite database path. The Docker image sets this to `/data/tastearr.db` and mounts `/data` as a volume. |
| `COVER_CACHE_DIR` | `""` | Cover-art cache directory. Empty = a `covers` dir next to the database. |
| `REFRESH_CRON` | `0 6 * * 1` | Cron expression for the weekly automatic refresh (Mon 06:00). Empty disables the automatic refresh; an invalid expression is rejected by Settings. |
| `MUSICBRAINZ_CONTACT` | `unknown@example.com` | Used to build a descriptive MusicBrainz User-Agent, as required by their API usage policy. **Set this to something identifying you** (an email or URL). |
| `APP_PASSWORD` | `""` | Shared password gating `/api/*`. Empty (default) = no auth, API is open — set one unless the host is private. See below. |
| `AUTO_APPROVE` | `false` | If `"true"`, artists flagged `compatible` are auto-approved on refresh instead of landing as `pending`. |

### Auth notes

- `APP_PASSWORD` gates every route under `/api/*` (suggestions, refresh,
  profile, settings). It does **not** gate `/artists.json` (the Lidarr feed)
  or `/api/health` — both are always reachable, since Lidarr can't send a
  custom header and health checks shouldn't require credentials.
- Requests authenticate via an `X-App-Password` header. When `APP_PASSWORD`
  is set, the UI shows a login form and keeps the password in the browser's
  `localStorage`.
- **Set a password if anyone else can reach port 8000.** With it empty (or
  left at the `change-me` placeholder) anyone on the network can change
  settings and trigger refreshes; Tastearr logs a warning at startup.
- Stored credentials (`LIDARR_API_KEY`, `DISCOGS_TOKEN`) are write-only over
  the API: `/api/settings` never returns them, only a `*_set` flag. Leaving
  the field blank in Settings keeps the stored value.

## Development

Backend:

```bash
python -m pip install -e '.[dev]'
pytest
```

Frontend:

```bash
cd frontend
npm install
npm run dev
```

The Vite dev server proxies `/api` and `/artists.json` to `http://localhost:8000`,
so run the backend (`uvicorn tastearr.main:app --reload --app-dir backend`) alongside
`npm run dev` for a working local UI.

## Non-negotiables

- **MusicBrainz rate limiting**: all lookups are throttled to 1 request/second
  with a descriptive `User-Agent` built from `MUSICBRAINZ_CONTACT`, per
  MusicBrainz's API usage policy. Set `MUSICBRAINZ_CONTACT` to your own
  contact info before running refreshes against real data.
- **Banned artists never come back**: once you ban an artist, they're
  recorded in a separate table keyed by MusicBrainz ID and excluded from the
  feed and from future refresh results, even if a source lists them again.
- **A failing source never aborts a refresh**: if a source fails to scrape (site down, blocked, parse error), that source is
  skipped and the refresh continues with the others rather than failing
  outright.
- **Tests never touch the network**: the backend test suite runs entirely
  against fixtures (`tests/fixtures/`) and mocked HTTP clients — no live
  requests to MusicBrainz, Lidarr, FlareSolverr, or the scrape sources.

## License

Tastearr is free software, released under the
[GNU General Public License v3.0 or later](LICENSE).
