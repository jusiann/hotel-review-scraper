"""SerpApi Google Maps Reviews collector (Free tier: 100 searches/month)."""

from __future__ import annotations

import logging
from typing import Any, Dict, List

from src.collectors.base import BaseCollector
from src.models import ReviewRecord
from src.quota import QuotaExceededError

logger = logging.getLogger(__name__)

SERPAPI_ENDPOINT = "https://serpapi.com/search.json"


class SerpApiCollector(BaseCollector):
    """Collects Turkish hotel reviews from Google Maps via SerpApi free tier.

    Efficiency strategy:
    - Caches discovered hotel data_ids in data/cache/serpapi_hotels.json so future runs
      spend 100% of free searches on reviews instead of hotel discovery.
    - Requests num=20 on paginated pages (with next_page_token) to maximize reviews per credit.
    """

    name = "serpapi_google_maps"
    quota_key = "serpapi"
    quota_unit = "istek"
    description = "SerpApi Google Maps Reviews API (hl=tr)"
    free_tier_info = "250 ücretsiz istek/ay — Kredi kartı GEREKMEZ! (sayfa başı 8-20 yorum)"

    def is_configured(self) -> bool:
        return bool(self.settings.serpapi_api_key)

    def _discover_hotels(self, queries: List[Dict[str, str]], cache: Dict[str, Any]) -> List[Dict[str, str]]:
        discovered: List[Dict[str, str]] = list(cache.get("hotels", []))
        known_ids = {h["data_id"] for h in discovered if h.get("data_id")}

        for item in queries:
            query = item.get("query", "").strip()
            city = item.get("city", "").strip()
            if not query:
                continue
            cache_key = f"q::{query.lower()}"
            if cache.get("searched_queries", {}).get(cache_key):
                continue
            if not self.quota.can_consume(self.quota_key, 1):
                logger.warning("[%s] Aylık ücretsiz kota dolu, otel keşfi durduruldu.", self.name)
                break

            params = {
                "engine": "google_maps",
                "q": query,
                "hl": "tr",
                "gl": "tr",
                "type": "search",
                "api_key": self.settings.serpapi_api_key,
            }
            logger.info("[%s] Otel aranıyor: %s", self.name, query)
            self.quota.consume(self.quota_key, 1)
            payload = self.http.get_json(SERPAPI_ENDPOINT, params=params)

            for place in payload.get("local_results", []):
                data_id = place.get("data_id")
                if not data_id or data_id in known_ids:
                    continue
                known_ids.add(data_id)
                discovered.append(
                    {
                        "data_id": data_id,
                        "name": place.get("title", ""),
                        "city": city,
                        "url": place.get("place_id_search") or place.get("link") or "",
                        "reviews_count": place.get("reviews", 0),
                    }
                )

            cache.setdefault("searched_queries", {})[cache_key] = True
            cache["hotels"] = discovered
            self.save_cache("serpapi_hotels.json", cache)
            self.polite_sleep(0.5, 1.0)
            # One query returns ~20 hotels; stop discovery early to keep quota for reviews
            if len(discovered) >= 15:
                break

        return discovered

    def parse_reviews_response(
        self,
        payload: Dict[str, Any],
        hotel_name: str,
        city: str,
        hotel_url: str,
        turkish_only: bool = True,
    ) -> List[ReviewRecord]:
        """Parse SerpApi google_maps_reviews JSON into canonical ReviewRecords."""
        records: List[ReviewRecord] = []
        place_info = payload.get("place_info") or {}
        resolved_hotel = hotel_name or place_info.get("title", "")

        for item in payload.get("reviews", []):
            # Prefer original Turkish snippet if available, else extracted snippet
            extracted = item.get("extracted_snippet") or {}
            text = (
                extracted.get("original")
                or item.get("snippet")
                or extracted.get("translated")
                or ""
            )
            pub_date = item.get("iso_date") or item.get("iso_date_of_last_edit") or item.get("date") or ""
            user = item.get("user") or {}

            rec = ReviewRecord(
                source=self.name,
                hotel_name=resolved_hotel,
                city=city,
                rating=item.get("rating"),
                rating_scale=5.0,
                text=text,
                language="tr",
                published_date=pub_date,
                author=user.get("name", ""),
                hotel_url=hotel_url or item.get("link", ""),
                review_id=f"serpapi_{item['review_id']}" if item.get("review_id") else "",
            )
            if self.filter_record(rec, turkish_only):
                records.append(rec)
        return records

    def collect(
        self,
        hotels_config: Dict[str, Any],
        *,
        max_reviews: int = 200,
        turkish_only: bool = True,
    ) -> List[ReviewRecord]:
        if not self.is_configured():
            logger.info("[%s] SERPAPI_API_KEY tanımlı değil, atlanıyor.", self.name)
            return []

        cache = self.load_cache("serpapi_hotels.json")
        # Priority 1: explicit data_ids in config/hotels.json (zero discovery cost)
        targets: List[Dict[str, str]] = list(hotels_config.get("serpapi_data_ids", []))
        if not targets:
            targets = self._discover_hotels(hotels_config.get("search_queries", []), cache)

        collected: List[ReviewRecord] = []
        pages_per_hotel = int(hotels_config.get("serpapi_max_pages_per_hotel", 5))

        for hotel in targets:
            if len(collected) >= max_reviews:
                break
            data_id = hotel.get("data_id", "").strip()
            if not data_id:
                continue
            if self.is_hotel_already_scraped_by_team(
                fid=data_id,
                hotel_name=hotel.get("name", ""),
                city=hotel.get("city", ""),
                url=hotel.get("url", ""),
            ):
                logger.info("[%s] Ekip tarafından daha önce çekilmiş, atlanıyor: %s", self.name, hotel.get("name", data_id))
                continue

            next_token = ""
            for page_idx in range(pages_per_hotel):
                if len(collected) >= max_reviews:
                    break
                if not self.quota.can_consume(self.quota_key, 1):
                    logger.warning("[%s] Aylık ücretsiz kota doldu (%s).", self.name, self.quota.used(self.quota_key))
                    return collected

                params: Dict[str, Any] = {
                    "engine": "google_maps_reviews",
                    "data_id": data_id,
                    "hl": "tr",
                    "sort_by": "newestFirst",
                    "api_key": self.settings.serpapi_api_key,
                }
                if next_token:
                    params["next_page_token"] = next_token
                    params["num"] = 20

                try:
                    self.quota.consume(self.quota_key, 1)
                    payload = self.http.get_json(SERPAPI_ENDPOINT, params=params)
                except QuotaExceededError:
                    return collected
                except Exception as exc:
                    logger.error("[%s] %s sayfa %d hatası: %s", self.name, hotel.get("name"), page_idx + 1, exc)
                    break

                batch = self.parse_reviews_response(
                    payload,
                    hotel_name=hotel.get("name", ""),
                    city=hotel.get("city", ""),
                    hotel_url=hotel.get("url", ""),
                    turkish_only=turkish_only,
                )
                collected.extend(batch)
                logger.info(
                    "[%s] %s (sayfa %d): +%d yorum (toplam: %d)",
                    self.name,
                    hotel.get("name", data_id),
                    page_idx + 1,
                    len(batch),
                    len(collected),
                )

                next_token = (payload.get("serpapi_pagination") or {}).get("next_page_token", "")
                if not next_token:
                    break
                self.polite_sleep(0.5, 1.2)

        return collected[:max_reviews]
