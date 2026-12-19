"""SearchApi.io Google Maps Reviews collector (Free tier: 100 searches, NO credit card)."""

from __future__ import annotations

import logging
from typing import Any, Dict, List

from src.collectors.base import BaseCollector
from src.models import ReviewRecord
from src.quota import QuotaExceededError

logger = logging.getLogger(__name__)

SEARCHAPI_ENDPOINT = "https://www.searchapi.io/api/v1/search"


class SearchApiCollector(BaseCollector):
    """Collects Turkish Google Maps hotel reviews via SearchApi.io free tier."""

    name = "searchapi_google_maps"
    quota_key = "searchapi"
    quota_unit = "istek"
    description = "SearchApi.io Google Maps Reviews API (hl=tr)"
    free_tier_info = "100 ücretsiz istek — Kredi kartı GEREKMEZ!"

    def is_configured(self) -> bool:
        return bool(self.settings.searchapi_api_key)

    def _discover_hotels(self, queries: List[Dict[str, str]], cache: Dict[str, Any]) -> List[Dict[str, str]]:
        hotels: List[Dict[str, str]] = list(cache.get("hotels", []))
        known_ids = {h.get("data_id") for h in hotels if h.get("data_id")}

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
                "engine": "google_maps",
                "q": query,
                "hl": "tr",
                "gl": "tr",
                "api_key": self.settings.searchapi_api_key,
            }
            logger.info("[%s] Otel aranıyor: %s", self.name, query)
            try:
                self.quota.consume(self.quota_key, 1)
                payload = self.http.get_json(SEARCHAPI_ENDPOINT, params=params)
            except QuotaExceededError:
                break
            except Exception as exc:
                logger.error("[%s] Otel arama hatası (%s): %s", self.name, query, exc)
                continue

            for place in payload.get("local_results", []):
                data_id = place.get("data_id")
                if not data_id or data_id in known_ids:
                    continue
                known_ids.add(data_id)
                hotels.append(
                    {
                        "data_id": data_id,
                        "name": place.get("title", ""),
                        "city": city,
                        "url": place.get("link", ""),
                    }
                )

            cache.setdefault("searched_queries", {})[cache_key] = True
            cache["hotels"] = hotels
            self.save_cache("searchapi_hotels.json", cache)
            if len(hotels) >= 15:
                break

        return hotels

    def parse_reviews_response(
        self,
        payload: Dict[str, Any],
        hotel_name: str,
        city: str,
        hotel_url: str,
        turkish_only: bool = True,
    ) -> List[ReviewRecord]:
        records: List[ReviewRecord] = []
        place = payload.get("place") or {}
        resolved_name = hotel_name or place.get("name", "")
        for item in payload.get("reviews", []):
            text = item.get("original_snippet") or item.get("snippet") or item.get("text") or ""
            pub_date = item.get("iso_date") or item.get("date") or ""
            user = item.get("user") or {}
            rec = ReviewRecord(
                source=self.name,
                hotel_name=resolved_name,
                city=city,
                rating=item.get("rating"),
                rating_scale=5.0,
                text=text,
                language="tr",
                published_date=str(pub_date),
                author=user.get("name", "") if isinstance(user, dict) else "",
                hotel_url=hotel_url,
                review_id=f"searchapi_{item['review_id']}" if item.get("review_id") else "",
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
            logger.info("[%s] SEARCHAPI_API_KEY tanımlı değil, atlanıyor.", self.name)
            return []

        cache = self.load_cache("searchapi_hotels.json")
        targets = list(hotels_config.get("serpapi_data_ids", [])) or self._discover_hotels(
            hotels_config.get("search_queries", []), cache
        )

        collected: List[ReviewRecord] = []
        pages_per_hotel = int(hotels_config.get("searchapi_max_pages_per_hotel", 5))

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
                    logger.warning("[%s] Ücretsiz kota limiti doldu.", self.name)
                    return collected

                params: Dict[str, Any] = {
                    "engine": "google_maps_reviews",
                    "data_id": data_id,
                    "hl": "tr",
                    "sort_by": "newest",
                    "api_key": self.settings.searchapi_api_key,
                }
                if next_token:
                    params["next_page_token"] = next_token

                try:
                    self.quota.consume(self.quota_key, 1)
                    payload = self.http.get_json(SEARCHAPI_ENDPOINT, params=params)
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
                next_token = (payload.get("pagination") or {}).get("next_page_token", "")
                if not next_token:
                    break
                self.polite_sleep(0.4, 0.9)

        return collected[:max_reviews]
