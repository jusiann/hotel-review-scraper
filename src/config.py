"""Configuration loader (.env + defaults) with zero external dependencies."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Dict

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = PROJECT_ROOT / "config"
DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
MERGED_DIR = DATA_DIR / "merged"
EXPORT_DIR = DATA_DIR / "export"
CACHE_DIR = DATA_DIR / "cache"
QUOTA_FILE = DATA_DIR / "quota_state.json"
DEFAULT_HOTELS_CONFIG = CONFIG_DIR / "hotels.json"
DEFAULT_LOCAL_TARGETS_CONFIG = CONFIG_DIR / "local_targets.json"


def load_dotenv_file(env_path: Path | None = None) -> Dict[str, str]:
    """Parse a simple .env file and populate os.environ without overwriting existing vars."""
    path = env_path or (PROJECT_ROOT / ".env")
    loaded: Dict[str, str] = {}
    if not path.exists():
        return loaded

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key:
            loaded[key] = value
            os.environ.setdefault(key, value)
    return loaded


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name, "").strip().lower()
    if not raw:
        return default
    return raw in ("1", "true", "yes", "evet", "on")


@dataclass(frozen=True)
class Settings:
    """Application settings loaded from environment variables."""

    # API Keys (Free-tier services)
    serpapi_api_key: str
    serper_api_key: str
    searchapi_api_key: str
    hasdata_api_key: str
    outscraper_api_key: str
    apify_api_token: str
    tripadvisor_api_key: str
    google_places_api_key: str

    # Monthly safe free-tier limits (auto-stop before hitting paid tiers)
    serpapi_monthly_limit: int            # requests (free: 250/mo, no card)
    serper_monthly_limit: int             # requests (free: 2500 starter, no card)
    searchapi_monthly_limit: int          # requests (free: 100 starter, no card)
    hasdata_monthly_limit: int            # requests (free: ~100 review pages / 1000 credits/mo, no card)
    outscraper_monthly_limit: int         # reviews (free: 500/mo, no card)
    apify_tripadvisor_monthly_limit: int  # reviews (within $5/mo free credit, no card)
    apify_gmaps_monthly_limit: int        # reviews (within $5/mo free credit, no card)
    tripadvisor_monthly_limit: int        # requests (free: 5000/mo)
    google_places_monthly_limit: int      # requests (safe free-tier budget)

    # Team collaboration identity (per student)
    contributor_name: str
    team_slot: str

    # General behavior
    request_timeout: int
    min_delay_seconds: float
    max_delay_seconds: float
    csv_encoding: str
    turkish_only_default: bool
    playwright_headless: bool

    @classmethod
    def load(cls, env_path: Path | None = None) -> "Settings":
        load_dotenv_file(env_path)
        return cls(
            serpapi_api_key=os.getenv("SERPAPI_API_KEY", "").strip(),
            serper_api_key=os.getenv("SERPER_API_KEY", "").strip(),
            searchapi_api_key=os.getenv("SEARCHAPI_API_KEY", "").strip(),
            hasdata_api_key=os.getenv("HASDATA_API_KEY", "").strip(),
            outscraper_api_key=os.getenv("OUTSCRAPER_API_KEY", "").strip(),
            apify_api_token=os.getenv("APIFY_API_TOKEN", "").strip(),
            tripadvisor_api_key=os.getenv("TRIPADVISOR_API_KEY", "").strip(),
            google_places_api_key=os.getenv("GOOGLE_PLACES_API_KEY", "").strip(),
            serpapi_monthly_limit=_env_int("SERPAPI_MONTHLY_LIMIT", 240),
            serper_monthly_limit=_env_int("SERPER_MONTHLY_LIMIT", 2450),
            searchapi_monthly_limit=_env_int("SEARCHAPI_MONTHLY_LIMIT", 95),
            hasdata_monthly_limit=_env_int("HASDATA_MONTHLY_LIMIT", 95),
            outscraper_monthly_limit=_env_int("OUTSCRAPER_MONTHLY_LIMIT", 480),
            apify_tripadvisor_monthly_limit=_env_int("APIFY_TRIPADVISOR_MONTHLY_LIMIT", 500),
            apify_gmaps_monthly_limit=_env_int("APIFY_GMAPS_MONTHLY_LIMIT", 500),
            tripadvisor_monthly_limit=_env_int("TRIPADVISOR_MONTHLY_LIMIT", 4500),
            google_places_monthly_limit=_env_int("GOOGLE_PLACES_MONTHLY_LIMIT", 900),
            contributor_name=os.getenv("CONTRIBUTOR_NAME", "").strip(),
            team_slot=os.getenv("TEAM_SLOT", "").strip(),
            request_timeout=_env_int("REQUEST_TIMEOUT", 45),
            min_delay_seconds=_env_float("MIN_DELAY_SECONDS", 1.5),
            max_delay_seconds=_env_float("MAX_DELAY_SECONDS", 3.5),
            csv_encoding=os.getenv("CSV_ENCODING", "utf-8-sig").strip() or "utf-8-sig",
            turkish_only_default=_env_bool("TURKISH_ONLY", True),
            playwright_headless=_env_bool("PLAYWRIGHT_HEADLESS", True),
        )

    def quota_limits(self) -> Dict[str, int]:
        return {
            "serpapi": self.serpapi_monthly_limit,
            "serper": self.serper_monthly_limit,
            "searchapi": self.searchapi_monthly_limit,
            "hasdata": self.hasdata_monthly_limit,
            "outscraper": self.outscraper_monthly_limit,
            "apify_tripadvisor": self.apify_tripadvisor_monthly_limit,
            "apify_google_maps": self.apify_gmaps_monthly_limit,
            "tripadvisor_api": self.tripadvisor_monthly_limit,
            "google_places": self.google_places_monthly_limit,
        }


def ensure_data_dirs() -> None:
    """Create data directories if they do not exist."""
    for directory in (DATA_DIR, RAW_DIR, MERGED_DIR, EXPORT_DIR, CACHE_DIR):
        directory.mkdir(parents=True, exist_ok=True)
