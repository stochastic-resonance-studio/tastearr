from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    lidarr_url: str = ""
    lidarr_api_key: str = ""
    discogs_token: str = ""
    flaresolverr_url: str = "http://flaresolverr:8191"
    year_from: str = "2025"
    year_to: str = "2026"
    sources: str = "aoty,metacritic,pitchfork,bandcamp,consequence,sentireascoltare,ondarock,uproxx,lineofbestfit,quietus"  # every registered source (see sources/registry.py)
    genre_excludes: str = "Pop,Hip Hop,Rap,Trap"
    love_bonus: str = "25"
    db_path: str = "/data/tastearr.db"
    refresh_cron: str = "0 6 * * 1"  # Mon 06:00
    musicbrainz_contact: str = "unknown@example.com"
    app_password: str = ""
    cover_cache_dir: str = ""
    auto_approve: str = "false"


def get_settings() -> Settings:
    return Settings()
