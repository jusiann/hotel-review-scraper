"""Google Places API (New) collector (searchText with places.reviews fieldMask)."""

from __future__ import annotations

import logging
from typing import Any, Dict, List

from src.collectors.base import BaseCollector
from src.models import ReviewRecord
from src.quota import QuotaExceededError

logger = logging.getLogger(__name__)

PLACES_SEARCH_URL = "https://places.googleapis.com/v1/places:searchText"
FIELD_MASK = (
    "places.id,places.displayName,places.formattedAddress,"
    "places.googleMapsUri,places.reviews,nextPageToken"
)


class GooglePlacesCollector(BaseCollector):
    """Collects Turkish hotel reviews via Google Places API (New).

    A single searchText call returns up to 20 hotels AND up to 5 reviews per hotel
    (up to 100 reviews per single API call!). Supports pagination up to 3 pages/query.
    """

    name = "google_places"
    quota_key = "google_places"
    quota_unit = "istek"
    description = "Google Places API (New) Text Search + Reviews (languageCode=tr)"
    free_tier_info = "Aylık ücretsiz Google Cloud Places kotası (1 istekte ~100 yorum)"

    def is_configured(self) -> bool:
        return bool(self.settings.google_places_api_key)

    def parse_response(
        self,
        payload: Dict[str, Any],
        default_city: str = "",
        turkish_only: bool = True,
    ) -> List[ReviewRecord]:
        records: List[ReviewRecord] = []
        for place in payload.get("places", []):
            display = place.get("displayName") or {}
            hotel_name = display.get("text", "")
            hotel_url = place.get("googleMapsUri", "")
            city = default_city

            for rev in place.get("reviews", []):
                # Prefer originalText so we capture genuine Turkish reviews instead of machine translations
                orig = rev.get("originalText") or {}
                txt_obj = rev.get("text") or {}
                text = orig.get("text") or txt_obj.get("text") or ""
                lang = orig.get("languageCode") or txt_obj.get("languageCode") or "tr"
                author_info = rev.get("authorAttribution") or {}
                pub_date = rev.get("publishTime") or rev.get("relativePublishTimeDescription") or ""
                raw_name = rev.get("name", "")
                rev_id = f"gplaces_{raw_name.split('/')[-1]}" if raw_name else ""

                rec = ReviewRecord(
                    source=self.name,
                    hotel_name=hotel_name,
                    city=city,
                    rating=rev.get("rating"),
                    rating_scale=5.0,
                    text=text,
                    language=lang,
                    published_date=pub_date,
                    author=author_info.get("displayName", ""),
                    hotel_url=hotel_url,
                    review_id=rev_id,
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
            logger.info("[%s] GOOGLE_PLACES_API_KEY tanımlı değil, atlanıyor.", self.name)
            return []

        headers = {
            "X-Goog-Api-Key": self.settings.google_places_api_key,
            "X-Goog-FieldMask": FIELD_MASK,
        }
        queries = hotels_config.get("search_queries", [])
        collected: List[ReviewRecord] = []

        for item in queries:
            if len(collected) >= max_reviews:
                break
            query = item.get("query", "").strip()
            city = item.get("city", "").strip()
            if not query:
                continue

            page_token = ""
            for page_idx in range(3):
                if len(collected) >= max_reviews:
                    break
                if not self.quota.can_consume(self.quota_key, 1):
                    logger.warning("[%s] Aylık kota limiti doldu.", self.name)
                    return collected

                body: Dict[str, Any] = {
                    "textQuery": query,
                    "languageCode": "tr",
                    "regionCode": "TR",
                    "pageSize": 20,
                }
                if page_token:
                    body["pageToken"] = page_token

                try:
                    self.quota.consume(self.quota_key, 1)
                    payload = self.http.post_json(PLACES_SEARCH_URL, headers=headers, json_body=body)
                except QuotaExceededError:
                    return collected
                except Exception as exc:
                    logger.error("[%s] %s sayfa %d hatası: %s", self.name, query, page_idx + 1, exc)
                    break

                batch = self.parse_response(payload, default_city=city, turkish_only=turkish_only)
                collected.extend(batch)
                logger.info(
                    "[%s] %s (sayfa %d): +%d Türkçe yorum (toplam: %d)",
                    self.name,
                    query,
                    page_idx + 1,
                    len(batch),
                    len(collected),
                )

                page_token = payload.get("nextPageToken", "")
                if not page_token:
                    break
                self.polite_sleep(0.5, 1.0)

        return collected[:max_reviews]
