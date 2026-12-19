"""Outscraper Google Maps Reviews v3 collector (Free tier: 500 reviews/month)."""

from __future__ import annotations

import logging
import time
from typing import Any, Dict, List

from src.collectors.base import BaseCollector
from src.models import ReviewRecord
from src.quota import QuotaExceededError

logger = logging.getLogger(__name__)

OUTSCRAPER_ENDPOINT = "https://api.app.outscraper.com/maps/reviews-v3"


class OutscraperCollector(BaseCollector):
    """Collects Turkish Google Maps hotel reviews via Outscraper's free monthly allowance."""

    name = "outscraper_google_maps"
    quota_key = "outscraper"
    quota_unit = "yorum"
    description = "Outscraper Google Maps Reviews API v3 (language=tr)"
    free_tier_info = "500 ücretsiz yorum/ay"

    def is_configured(self) -> bool:
        return bool(self.settings.outscraper_api_key)

    def parse_response(
        self,
        payload: Dict[str, Any],
        default_city: str = "",
        turkish_only: bool = True,
    ) -> List[ReviewRecord]:
        records: List[ReviewRecord] = []
        places = payload.get("data") or []
        for place in places:
            if not isinstance(place, dict):
                continue
            hotel_name = place.get("name", "")
            city = place.get("city") or default_city
            hotel_url = place.get("google_id") or place.get("place_id") or ""
            for rev in place.get("reviews_data") or []:
                text = rev.get("review_text") or ""
                pub_date = rev.get("review_datetime_utc") or rev.get("review_timestamp") or ""
                rec = ReviewRecord(
                    source=self.name,
                    hotel_name=hotel_name,
                    city=city,
                    rating=rev.get("review_rating"),
                    rating_scale=5.0,
                    text=text,
                    language=rev.get("review_language") or "tr",
                    published_date=str(pub_date),
                    author=rev.get("author_title", ""),
                    hotel_url=rev.get("review_link") or hotel_url,
                    review_id=f"outscraper_{rev['review_id']}" if rev.get("review_id") else "",
                )
                if self.filter_record(rec, turkish_only):
                    records.append(rec)
        return records

    def _poll_if_pending(self, payload: Dict[str, Any], headers: Dict[str, str]) -> Dict[str, Any]:
        status = str(payload.get("status", "")).lower()
        results_url = payload.get("results_location", "")
        if status != "pending" or not results_url:
            return payload

        for _ in range(30):
            time.sleep(4)
            polled = self.http.get_json(results_url, headers=headers)
            if str(polled.get("status", "")).lower() in ("success", "error"):
                return polled
        return payload

    def collect(
        self,
        hotels_config: Dict[str, Any],
        *,
        max_reviews: int = 200,
        turkish_only: bool = True,
    ) -> List[ReviewRecord]:
        if not self.is_configured():
            logger.info("[%s] OUTSCRAPER_API_KEY tanımlı değil, atlanıyor.", self.name)
            return []

        remaining_quota = self.quota.remaining(self.quota_key)
        budget = min(max_reviews, remaining_quota)
        if budget <= 0:
            logger.warning("[%s] Aylık ücretsiz kota doldu.", self.name)
            return []

        targets = hotels_config.get("outscraper_queries") or hotels_config.get("hotel_names", [])
        if not targets:
            return []

        headers = {"X-API-KEY": self.settings.outscraper_api_key}
        collected: List[ReviewRecord] = []
        per_hotel_default = max(10, min(100, budget // max(1, min(len(targets), 10))))

        for item in targets:
            remaining_budget = budget - len(collected)
            if remaining_budget <= 0:
                break

            if isinstance(item, dict):
                query = item.get("query") or item.get("name", "")
                city = item.get("city", "")
            else:
                query = str(item)
                city = ""
            if not query:
                continue

            req_limit = min(per_hotel_default, remaining_budget)
            params = {
                "query": query,
                "reviewsLimit": req_limit,
                "language": "tr",
                "region": "TR",
                "sort": "newest",
                "ignoreEmpty": "true",
                "async": "false",
            }
            logger.info("[%s] Çekiliyor: %s (limit=%d)", self.name, query, req_limit)
            try:
                payload = self.http.get_json(OUTSCRAPER_ENDPOINT, params=params, headers=headers)
                payload = self._poll_if_pending(payload, headers)
            except Exception as exc:
                logger.error("[%s] %s hatası: %s", self.name, query, exc)
                continue

            raw_count = sum(
                len((p or {}).get("reviews_data") or [])
                for p in (payload.get("data") or [])
                if isinstance(p, dict)
            )
            try:
                if raw_count > 0:
                    self.quota.consume(self.quota_key, min(raw_count, self.quota.remaining(self.quota_key)))
            except QuotaExceededError:
                pass

            batch = self.parse_response(payload, default_city=city, turkish_only=turkish_only)
            collected.extend(batch)
            logger.info("[%s] %s -> +%d Türkçe yorum (toplam: %d)", self.name, query, len(batch), len(collected))
            self.polite_sleep(1.0, 2.0)

        return collected[:budget]
