"""Base interface and shared helpers for all independent review collectors."""

from __future__ import annotations

import json
import logging
import random
import time
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.config import CACHE_DIR, Settings
from src.http_client import HttpClient
from src.models import ReviewRecord, is_likely_turkish
from src.quota import QuotaTracker

logger = logging.getLogger(__name__)


class BaseCollector(ABC):
    """Abstract base class for each independent review provider."""

    name: str = ""
    quota_key: str = ""
    quota_unit: str = "request"
    description: str = ""
    free_tier_info: str = ""

    def __init__(
        self,
        settings: Settings,
        quota: QuotaTracker,
        http: Optional[HttpClient] = None,
        team_registry: Any = None,
        contributor: str = "",
    ) -> None:
        self.settings = settings
        self.quota = quota
        self.http = http or HttpClient(timeout=settings.request_timeout)
        self.team_registry = team_registry
        self.contributor = contributor or settings.contributor_name

    @abstractmethod
    def is_configured(self) -> bool:
        """Return True if required API keys/prerequisites are ready."""

    @abstractmethod
    def collect(
        self,
        hotels_config: Dict[str, Any],
        *,
        max_reviews: int = 200,
        turkish_only: bool = True,
    ) -> List[ReviewRecord]:
        """Collect up to max_reviews records from this source."""

    def polite_sleep(self, min_s: Optional[float] = None, max_s: Optional[float] = None) -> None:
        low = self.settings.min_delay_seconds if min_s is None else min_s
        high = self.settings.max_delay_seconds if max_s is None else max_s
        if high > 0:
            time.sleep(random.uniform(max(0.0, low), max(low, high)))

    def is_hotel_already_scraped_by_team(
        self,
        *,
        hotel_id: str = "",
        cid: str = "",
        fid: str = "",
        place_id: str = "",
        hotel_name: str = "",
        city: str = "",
        url: str = "",
    ) -> bool:
        if self.team_registry is None:
            return False
        return bool(
            self.team_registry.is_hotel_scraped(
                hotel_id=hotel_id,
                cid=cid,
                fid=fid,
                place_id=place_id,
                hotel_name=hotel_name,
                city=city,
                url=url,
            )
        )

    def filter_record(self, rec: ReviewRecord, turkish_only: bool) -> bool:
        if not rec.text:
            return False
        if turkish_only and not is_likely_turkish(rec.text, rec.language):
            return False
        if self.team_registry is not None and self.team_registry.is_review_seen(rec.content_hash):
            return False
        return True

    def load_cache(self, filename: str) -> Dict[str, Any]:
        path = CACHE_DIR / filename
        if not path.exists():
            return {}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, json.JSONDecodeError):
            return {}

    def save_cache(self, filename: str, payload: Dict[str, Any]) -> Path:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        path = CACHE_DIR / filename
        path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        return path
