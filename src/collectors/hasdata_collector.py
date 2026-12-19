"""HasData Google Maps Reviews collector (Free tier: 1,000 credits/month, NO credit card)."""

from __future__ import annotations

import logging
from typing import Any, Dict, List

from src.collectors.base import BaseCollector
from src.models import ReviewRecord
from src.quota import QuotaExceededError

logger = logging.getLogger(__name__)

HASDATA_SEARCH_URL = "https://api.hasdata.com/scrape/google-maps/search"
HASDATA_REVIEWS_URL = "https://api.hasdata.com/scrape/google-maps/reviews"


class HasDataCollector(BaseCollector):
    """Collects Turkish Google Maps hotel reviews via HasData (1,000 free credits/mo, no card)."""

    name = "hasdata_google_maps"
    quota_key = "hasdata"
    quota_unit = "istek"
    description = "HasData Google Maps Reviews API (hl=tr)"
    free_tier_info = "1.000 ücretsiz kredi/ay (~100 yorum sayfası) — Kredi kartı GEREKMEZ!"

    def is_configured(self) -> bool:
        return bool(self.settings.hasdata_api_key)

    def _headers(self) -> Dict[str, str]:
        return {"x-api-key": self.settings.hasdata_api_key}

    def _discover_hotels(self, queries: List[Dict[str, str]], cache: Dict[str, Any]) -> List[Dict[str, str]]:
        hotels: List[Dict[str, str]] = list(cache.get("hotels", []))
        known = {h.get("dataId") or h.get("placeId") for h in hotels}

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

            params = {"q": query, "hl": "tr", "gl": "tr"}
            logger.info("[%s] Otel aranıyor: %s", self.name, query)
            try:
                self.quota.consume(self.quota_key, 1)
                payload = self.http.get_json(HASDATA_SEARCH_URL, params=params, headers=self._headers())
            except QuotaExceededError:
                break
            except Exception as exc:
                logger.error("[%s] Otel arama hatası (%s): %s", self.name, query, exc)
                continue

            for place in payload.get("localResults") or payload.get("local_results") or []:
                data_id = place.get("dataId") or place.get("data_id") or ""
                place_id = place.get("placeId") or place.get("place_id") or ""
                ident = data_id or place_id
                if not ident or ident in known:
                    continue
                known.add(ident)
                hotels.append(
                    {
                        "dataId": data_id,
                        "placeId": place_id,
                        "name": place.get("title", ""),
                        "city": city,
                        "url": place.get("link", ""),
                    }
                )

            cache.setdefault("searched_queries", {})[cache_key] = True
            cache["hotels"] = hotels
            self.save_cache("hasdata_hotels.json", cache)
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
        place_info = payload.get("placeInfo") or payload.get("place_info") or {}
        resolved_name = hotel_name or place_info.get("title", "")

        for item in payload.get("reviews", []):
            extracted = item.get("extractedSnippet") or item.get("extracted_snippet") or {}
            text = (
                extracted.get("original")
                or item.get("snippet")
                or item.get("text")
                or extracted.get("translated")
                or ""
            )
            pub_date = item.get("isoDate") or item.get("iso_date") or item.get("date") or ""
            user = item.get("user") or {}
            rev_id = item.get("reviewId") or item.get("review_id") or ""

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
                review_id=f"hasdata_{rev_id}" if rev_id else "",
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
            logger.info("[%s] HASDATA_API_KEY tanımlı değil, atlanıyor.", self.name)
            return []

        cache = self.load_cache("hasdata_hotels.json")
        targets = self._discover_hotels(hotels_config.get("search_queries", []), cache)
        pages_per_hotel = int(hotels_config.get("hasdata_max_pages_per_hotel", 5))
        collected: List[ReviewRecord] = []

        for hotel in targets:
            if len(collected) >= max_reviews:
                break
            if self.is_hotel_already_scraped_by_team(
                fid=str(hotel.get("dataId") or ""),
                place_id=str(hotel.get("placeId") or ""),
                hotel_name=str(hotel.get("name") or ""),
                city=str(hotel.get("city") or ""),
                url=str(hotel.get("url") or ""),
            ):
                logger.info("[%s] Ekip tarafından daha önce çekilmiş, atlanıyor: %s", self.name, hotel.get("name"))
                continue
            next_token = ""
            for page_idx in range(pages_per_hotel):
                if len(collected) >= max_reviews:
                    break
                if not self.quota.can_consume(self.quota_key, 1):
                    logger.warning("[%s] Aylık ücretsiz kota doldu.", self.name)
                    return collected

                params: Dict[str, Any] = {"hl": "tr", "sortBy": "newestFirst"}
                if hotel.get("dataId"):
                    params["dataId"] = hotel["dataId"]
                elif hotel.get("placeId"):
                    params["placeId"] = hotel["placeId"]
                else:
                    break
                if next_token:
                    params["nextPageToken"] = next_token

                try:
                    self.quota.consume(self.quota_key, 1)
                    payload = self.http.get_json(HASDATA_REVIEWS_URL, params=params, headers=self._headers())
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
                pagination = payload.get("pagination") or {}
                next_token = pagination.get("nextPageToken") or pagination.get("next_page_token") or ""
                if not next_token:
                    break
                self.polite_sleep(0.4, 0.9)

        return collected[:max_reviews]
