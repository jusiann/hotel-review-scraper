"""Official TripAdvisor Content API v1 collector (Free tier: 5,000 calls/month)."""

from __future__ import annotations

import logging
from typing import Any, Dict, List

from src.collectors.base import BaseCollector
from src.models import ReviewRecord
from src.quota import QuotaExceededError

logger = logging.getLogger(__name__)

TA_API_BASE = "https://api.content.tripadvisor.com/api/v1"


class TripAdvisorApiCollector(BaseCollector):
    """Collects official Turkish hotel reviews via TripAdvisor Content API v1.

    Free tier offers 5,000 requests/month (up to 5 recent reviews per hotel location).
    By searching hotels across many Turkish cities/districts and caching location_ids,
    you can cleanly harvest thousands of official Turkish reviews + 1-5 ratings for free.
    """

    name = "tripadvisor_api"
    quota_key = "tripadvisor_api"
    quota_unit = "istek"
    description = "Resmî TripAdvisor Content API v1 (language=tr)"
    free_tier_info = "5.000 ücretsiz istek/ay (otel başı 5 güncel yorum)"

    def is_configured(self) -> bool:
        return bool(self.settings.tripadvisor_api_key)

    def _discover_locations(self, queries: List[Dict[str, str]], cache: Dict[str, Any]) -> List[Dict[str, str]]:
        locations: List[Dict[str, str]] = list(cache.get("locations", []))
        known_ids = {str(loc["location_id"]) for loc in locations if loc.get("location_id")}

        for item in queries:
            query = item.get("query", "").strip()
            city = item.get("city", "").strip()
            if not query:
                continue
            cache_key = f"q::{query.lower()}"
            if cache.get("searched_queries", {}).get(cache_key):
                continue
            if not self.quota.can_consume(self.quota_key, 1):
                break

            params = {
                "key": self.settings.tripadvisor_api_key,
                "searchQuery": query,
                "category": "hotels",
                "language": "tr",
            }
            logger.info("[%s] TripAdvisor otel aranıyor: %s", self.name, query)
            try:
                self.quota.consume(self.quota_key, 1)
                payload = self.http.get_json(f"{TA_API_BASE}/location/search", params=params)
            except QuotaExceededError:
                break
            except Exception as exc:
                logger.error("[%s] Arama hatası (%s): %s", self.name, query, exc)
                continue

            for loc in payload.get("data", []):
                loc_id = str(loc.get("location_id", "")).strip()
                if not loc_id or loc_id in known_ids:
                    continue
                known_ids.add(loc_id)
                addr = loc.get("address_obj") or {}
                locations.append(
                    {
                        "location_id": loc_id,
                        "name": loc.get("name", ""),
                        "city": city or addr.get("city", ""),
                    }
                )

            cache.setdefault("searched_queries", {})[cache_key] = True
            cache["locations"] = locations
            self.save_cache("tripadvisor_hotels.json", cache)
            self.polite_sleep(0.3, 0.7)

        return locations

    def parse_reviews_response(
        self,
        payload: Dict[str, Any],
        hotel_name: str,
        city: str,
        turkish_only: bool = True,
    ) -> List[ReviewRecord]:
        records: List[ReviewRecord] = []
        for item in payload.get("data", []):
            user = item.get("user") or {}
            rec = ReviewRecord(
                source=self.name,
                hotel_name=hotel_name,
                city=city,
                rating=item.get("rating"),
                rating_scale=5.0,
                title=item.get("title", ""),
                text=item.get("text", ""),
                language=item.get("lang") or "tr",
                published_date=item.get("published_date") or item.get("travel_date") or "",
                author=user.get("username", ""),
                hotel_url=item.get("url", ""),
                review_id=f"ta_api_{item['id']}" if item.get("id") else "",
            )
            if self.filter_record(rec, turkish_only):
                records.append(rec)
        return records

    def collect(
        self,
        hotels_config: Dict[str, Any],
        *,
        max_reviews: int = 500,
        turkish_only: bool = True,
    ) -> List[ReviewRecord]:
        if not self.is_configured():
            logger.info("[%s] TRIPADVISOR_API_KEY tanımlı değil, atlanıyor.", self.name)
            return []

        cache = self.load_cache("tripadvisor_hotels.json")
        fetched_ids = set(cache.get("fetched_location_ids", []))
        locations = self._discover_locations(hotels_config.get("search_queries", []), cache)

        collected: List[ReviewRecord] = []
        for loc in locations:
            if len(collected) >= max_reviews:
                break
            loc_id = str(loc.get("location_id", "")).strip()
            if not loc_id or loc_id in fetched_ids:
                continue
            if not self.quota.can_consume(self.quota_key, 1):
                logger.warning("[%s] Aylık ücretsiz kota doldu.", self.name)
                break

            params = {
                "key": self.settings.tripadvisor_api_key,
                "language": "tr" if turkish_only else "primary",
                "limit": 5,
            }
            try:
                self.quota.consume(self.quota_key, 1)
                payload = self.http.get_json(f"{TA_API_BASE}/location/{loc_id}/reviews", params=params)
            except QuotaExceededError:
                break
            except Exception as exc:
                logger.error("[%s] location_id=%s yorum hatası: %s", self.name, loc_id, exc)
                continue

            batch = self.parse_reviews_response(
                payload,
                hotel_name=loc.get("name", ""),
                city=loc.get("city", ""),
                turkish_only=turkish_only,
            )
            collected.extend(batch)
            fetched_ids.add(loc_id)
            cache["fetched_location_ids"] = sorted(fetched_ids)
            self.save_cache("tripadvisor_hotels.json", cache)
            logger.info("[%s] %s -> +%d yorum (toplam: %d)", self.name, loc.get("name"), len(batch), len(collected))
            self.polite_sleep(0.25, 0.5)

        return collected[:max_reviews]
