"""Apify collectors for TripAdvisor Reviews & Google Maps Reviews (Free tier: $5/month credit)."""

from __future__ import annotations

import logging
import time
from typing import Any, Dict, List

from src.collectors.base import BaseCollector
from src.models import ReviewRecord
from src.quota import QuotaExceededError

logger = logging.getLogger(__name__)

APIFY_BASE = "https://api.apify.com/v2"


class _BaseApifyCollector(BaseCollector):
    """Shared async Actor run + polling + dataset retrieval for Apify Actors."""

    actor_id: str = ""

    def is_configured(self) -> bool:
        return bool(self.settings.apify_api_token)

    def _run_actor_and_fetch_items(self, actor_input: Dict[str, Any], timeout_seconds: int = 300) -> List[Dict[str, Any]]:
        token = self.settings.apify_api_token
        run_url = f"{APIFY_BASE}/acts/{self.actor_id}/runs"
        run_resp = self.http.post_json(run_url, params={"token": token}, json_body=actor_input)
        run_data = run_resp.get("data") or {}
        run_id = run_data.get("id")
        dataset_id = run_data.get("defaultDatasetId")
        if not run_id:
            raise RuntimeError(f"Apify actor başlatılamadı: {run_resp}")

        status_url = f"{APIFY_BASE}/actor-runs/{run_id}"
        deadline = time.time() + timeout_seconds
        status = run_data.get("status", "RUNNING")

        while status in ("READY", "RUNNING") and time.time() < deadline:
            time.sleep(5)
            polled = self.http.get_json(status_url, params={"token": token})
            pdata = polled.get("data") or {}
            status = pdata.get("status", status)
            dataset_id = pdata.get("defaultDatasetId") or dataset_id

        if status != "SUCCEEDED":
            raise RuntimeError(f"Apify actor başarısız/zaman aşımı (status={status}, run_id={run_id})")

        items_url = f"{APIFY_BASE}/datasets/{dataset_id}/items"
        items = self.http.get_json(items_url, params={"token": token, "clean": "true", "format": "json"})
        return items if isinstance(items, list) else []


class ApifyTripAdvisorCollector(_BaseApifyCollector):
    """Collects Turkish TripAdvisor hotel reviews via maxcopell/tripadvisor-reviews."""

    name = "apify_tripadvisor"
    quota_key = "apify_tripadvisor"
    quota_unit = "yorum"
    actor_id = "maxcopell~tripadvisor-reviews"
    description = "Apify TripAdvisor Reviews Scraper (maxcopell/tripadvisor-reviews)"
    free_tier_info = "Aylık $5 ücretsiz kredi (~500-2000 yorum)"

    def parse_items(
        self,
        items: List[Dict[str, Any]],
        url_meta: Dict[str, Dict[str, str]],
        turkish_only: bool = True,
    ) -> List[ReviewRecord]:
        records: List[ReviewRecord] = []
        for item in items:
            place_info = item.get("placeInfo") or {}
            hotel_url = place_info.get("webUrl") or item.get("url") or ""
            meta = url_meta.get(hotel_url, {})
            hotel_name = place_info.get("name") or meta.get("name") or item.get("hotelName") or ""
            city = meta.get("city") or (place_info.get("addressObj") or {}).get("city") or ""
            user = item.get("user") or {}

            rec = ReviewRecord(
                source=self.name,
                hotel_name=hotel_name,
                city=city,
                rating=item.get("rating"),
                rating_scale=5.0,
                title=item.get("title", ""),
                text=item.get("text", ""),
                language=item.get("lang") or item.get("language") or "tr",
                published_date=item.get("publishedDate") or item.get("travelDate") or "",
                author=user.get("username") or user.get("name") or "",
                hotel_url=hotel_url,
                review_id=f"apify_ta_{item['id']}" if item.get("id") else "",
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
            logger.info("[%s] APIFY_API_TOKEN tanımlı değil, atlanıyor.", self.name)
            return []

        budget = min(max_reviews, self.quota.remaining(self.quota_key))
        if budget <= 0:
            logger.warning("[%s] Aylık ücretsiz kota limiti doldu.", self.name)
            return []

        ta_targets = hotels_config.get("tripadvisor_urls", [])
        if not ta_targets:
            logger.info("[%s] config/hotels.json içinde tripadvisor_urls boş.", self.name)
            return []

        start_urls = []
        url_meta: Dict[str, Dict[str, str]] = {}
        for entry in ta_targets:
            url = entry.get("url", "").strip() if isinstance(entry, dict) else str(entry).strip()
            if not url:
                continue
            start_urls.append({"url": url})
            if isinstance(entry, dict):
                url_meta[url] = entry

        if not start_urls:
            return []

        per_url = max(10, budget // len(start_urls))
        actor_input = {
            "startUrls": start_urls,
            "maxItemsPerQuery": per_url,
            "maxReviews": per_url,
            "reviewRatings": ["ALL_REVIEW_RATINGS"],
            "reviewsLanguages": ["tr"] if turkish_only else ["ALL_REVIEW_LANGUAGES"],
        }

        logger.info("[%s] %d TripAdvisor URL için Apify actor başlatılıyor (URL başı ~%d yorum)...", self.name, len(start_urls), per_url)
        items = self._run_actor_and_fetch_items(actor_input)
        records = self.parse_items(items, url_meta, turkish_only=turkish_only)

        try:
            if items:
                self.quota.consume(self.quota_key, min(len(items), self.quota.remaining(self.quota_key)))
        except QuotaExceededError:
            pass

        return records[:budget]


class ApifyGoogleMapsCollector(_BaseApifyCollector):
    """Collects Turkish Google Maps hotel reviews via compass/google-maps-reviews-scraper."""

    name = "apify_google_maps"
    quota_key = "apify_google_maps"
    quota_unit = "yorum"
    actor_id = "compass~google-maps-reviews-scraper"
    description = "Apify Google Maps Reviews Scraper (compass/google-maps-reviews-scraper)"
    free_tier_info = "Aylık $5 ücretsiz kredi (~500-2000 yorum)"

    def parse_items(
        self,
        items: List[Dict[str, Any]],
        url_meta: Dict[str, Dict[str, str]],
        turkish_only: bool = True,
    ) -> List[ReviewRecord]:
        records: List[ReviewRecord] = []
        for item in items:
            hotel_url = item.get("url") or ""
            meta = url_meta.get(hotel_url, {})
            hotel_name = item.get("title") or meta.get("name") or ""
            city = item.get("city") or meta.get("city") or ""
            text = item.get("text") or item.get("textTranslated") or ""
            pub_date = item.get("publishedAtDate") or item.get("publishAt") or ""

            rec = ReviewRecord(
                source=self.name,
                hotel_name=hotel_name,
                city=city,
                rating=item.get("stars"),
                rating_scale=5.0,
                text=text,
                language=item.get("originalLanguage") or "tr",
                published_date=str(pub_date),
                author=item.get("name", ""),
                hotel_url=hotel_url,
                review_id=f"apify_gm_{item['reviewId']}" if item.get("reviewId") else "",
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
            logger.info("[%s] APIFY_API_TOKEN tanımlı değil, atlanıyor.", self.name)
            return []

        budget = min(max_reviews, self.quota.remaining(self.quota_key))
        if budget <= 0:
            logger.warning("[%s] Aylık ücretsiz kota limiti doldu.", self.name)
            return []

        gm_targets = hotels_config.get("google_maps_urls", [])
        start_urls = []
        url_meta: Dict[str, Dict[str, str]] = {}
        for entry in gm_targets:
            url = entry.get("url", "").strip() if isinstance(entry, dict) else str(entry).strip()
            if not url:
                continue
            start_urls.append({"url": url})
            if isinstance(entry, dict):
                url_meta[url] = entry

        if not start_urls:
            logger.info("[%s] config/hotels.json içinde google_maps_urls boş.", self.name)
            return []

        per_url = max(10, budget // len(start_urls))
        actor_input = {
            "startUrls": start_urls,
            "maxReviews": per_url,
            "reviewsSort": "newest",
            "language": "tr",
            "personalData": False,
        }

        logger.info("[%s] %d Google Maps URL için Apify actor başlatılıyor...", self.name, len(start_urls))
        items = self._run_actor_and_fetch_items(actor_input)
        records = self.parse_items(items, url_meta, turkish_only=turkish_only)

        try:
            if items:
                self.quota.consume(self.quota_key, min(len(items), self.quota.remaining(self.quota_key)))
        except QuotaExceededError:
            pass

        return records[:budget]
