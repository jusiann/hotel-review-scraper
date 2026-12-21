"""Serper.dev Google Maps & Reviews collector (Free tier: 2,500 credits, NO credit card).

High-yield design:
- Discovers Turkish hotels via POST https://google.serper.dev/maps (20 hotels / 3 credits),
  prioritizing domestic-Turkish-heavy cities to maximize Turkish review ratio per credit.
- Pulls 20 full, untruncated reviews per 1 credit via POST https://google.serper.dev/reviews
  with cursor pagination (nextPageToken) and sortBy='newest'.
- Smart Turkish-yield guard: skips a hotel if 2 consecutive pages return < 6 Turkish reviews,
  preventing credit waste on foreign-tourist-only resorts.
- Incremental CSV flushing + resumable checkpointing after every hotel.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List

from src.collectors.base import BaseCollector
from src.config import EXPORT_DIR, MERGED_DIR, RAW_DIR
from src.models import ReviewRecord
from src.quota import QuotaExceededError
from src.storage import (
    PLAYWRIGHT_SOURCES,
    append_reviews_to_source_csv,
    export_delivery_csv,
    merge_all_sources,
)
from src.team import CONTRIBUTORS_DIR, save_contributor_reviews

logger = logging.getLogger(__name__)

SERPER_MAPS_URL = "https://google.serper.dev/maps"
SERPER_REVIEWS_URL = "https://google.serper.dev/reviews"

# Cities with very high domestic Turkish guest share (maximizes Turkish reviews per credit)
DOMESTIC_PRIORITY_CITIES = (
    "Afyonkarahisar",
    "Sakarya",
    "Bursa",
    "Bolu",
    "Yalova",
    "Kocaeli",
    "Ankara",
    "Eskişehir",
    "İzmir",
    "Balıkesir",
    "Çanakkale",
    "Aydın",
    "Denizli",
    "Kütahya",
    "Konya",
    "Gaziantep",
    "Trabzon",
    "Samsun",
    "Ordu",
    "Bartın",
    "Kayseri",
    "Erzurum",
    "Mersin",
    "Adana",
    "Mardin",
    "Şanlıurfa",
    "Muğla",
    "Nevşehir",
    "İstanbul",
    "Antalya",
)


def _city_priority(city: str) -> int:
    try:
        return DOMESTIC_PRIORITY_CITIES.index(city)
    except ValueError:
        return len(DOMESTIC_PRIORITY_CITIES)


def _normalize_iso_date(raw: Any) -> str:
    text = str(raw or "").strip()
    if len(text) >= 10 and text[4:5] == "-" and text[7:8] == "-":
        return text[:10]
    return text


class SerperCollector(BaseCollector):
    """Collects Turkish Google Maps hotel reviews via Serper.dev (2,500 free credits, no card)."""

    name = "serper_google_maps"
    quota_key = "serper"
    quota_unit = "kredi"
    description = "Serper.dev Google Maps + Reviews API (20 yorum / 1 kredi, hl=tr, gl=tr)"
    free_tier_info = "2.500 ücretsiz kredi — Kredi kartı GEREKMEZ! (~25.000-40.000+ yorum)"

    def is_configured(self) -> bool:
        return bool(self.settings.serper_api_key)

    def _headers(self) -> Dict[str, str]:
        return {"X-API-KEY": self.settings.serper_api_key}

    def _consume_credits(self, credits_used: int) -> None:
        rem = self.quota.remaining(self.quota_key)
        if credits_used > 0 and rem > 0:
            self.quota.consume(self.quota_key, min(credits_used, rem))

    def _discover_batch(
        self,
        queries: List[Dict[str, str]],
        cache: Dict[str, Any],
        batch_size: int = 8,
    ) -> List[Dict[str, Any]]:
        hotels: List[Dict[str, Any]] = list(cache.get("hotels", []))
        known = {h.get("cid") or h.get("fid") or h.get("placeId") for h in hotels}
        searched = cache.setdefault("searched_queries", {})

        # Sort queries so domestic-Turkish-heavy cities are discovered first
        ordered = sorted(queries, key=lambda q: _city_priority(q.get("city", "")))
        newly_searched = 0

        for item in ordered:
            if newly_searched >= batch_size:
                break
            query = item.get("query", "").strip()
            city = item.get("city", "").strip()
            if not query:
                continue
            key = f"q::{query.lower()}"
            if searched.get(key):
                continue
            if not self.quota.can_consume(self.quota_key, 3):
                break

            body = {"q": query, "gl": "tr", "hl": "tr"}
            logger.info("[%s] Otel keşfi (/maps): %s", self.name, query)
            try:
                payload = self.http.post_json(SERPER_MAPS_URL, headers=self._headers(), json_body=body)
                self._consume_credits(int(payload.get("credits", 3)))
            except QuotaExceededError:
                break
            except Exception as exc:
                logger.error("[%s] Otel arama hatası (%s): %s", self.name, query, exc)
                continue

            added_here = 0
            for place in payload.get("places", []):
                cid = str(place.get("cid") or "").strip()
                fid = str(place.get("fid") or "").strip()
                place_id = str(place.get("placeId") or "").strip()
                ident = cid or fid or place_id
                rating_count = int(place.get("ratingCount") or 0)
                if not ident or ident in known or rating_count < 30:
                    continue
                known.add(ident)
                hotels.append(
                    {
                        "cid": cid,
                        "fid": fid,
                        "placeId": place_id,
                        "name": place.get("title", ""),
                        "city": city,
                        "url": place.get("website", ""),
                        "ratingCount": rating_count,
                    }
                )
                added_here += 1

            searched[key] = True
            newly_searched += 1
            # Sort discovered hotels by domestic priority then highest review count
            hotels.sort(key=lambda h: (_city_priority(h.get("city", "")), -int(h.get("ratingCount") or 0)))
            cache["hotels"] = hotels
            self.save_cache("serper_hotels.json", cache)
            logger.info("[%s] %s -> +%d otel (toplam havuz: %d)", self.name, query, added_here, len(hotels))
            self.polite_sleep(0.15, 0.35)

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
        for item in payload.get("reviews", []):
            text = item.get("snippet") or item.get("text") or ""
            pub_date = _normalize_iso_date(item.get("isoDate") or item.get("date") or "")
            user = item.get("user") or {}
            author = user.get("name", "") if isinstance(user, dict) else str(user)
            rev_id = item.get("id") or ""

            rec = ReviewRecord(
                source=self.name,
                hotel_name=hotel_name,
                city=city,
                rating=item.get("rating"),
                rating_scale=5.0,
                text=text,
                language="tr",
                published_date=pub_date,
                author=author,
                hotel_url=hotel_url,
                review_id=f"serper_{rev_id}" if rev_id else "",
            )
            if self.filter_record(rec, turkish_only):
                records.append(rec)
        return records

    def collect(
        self,
        hotels_config: Dict[str, Any],
        *,
        max_reviews: int = 50000,
        turkish_only: bool = True,
    ) -> List[ReviewRecord]:
        if not self.is_configured():
            logger.info("[%s] SERPER_API_KEY tanımlı değil, atlanıyor.", self.name)
            return []

        cache = self.load_cache("serper_hotels.json")
        done_hotels = set(cache.get("completed_hotels", []))
        queries = list(hotels_config.get("search_queries", []))
        hotels = list(cache.get("hotels", []))
        pages_per_hotel = int(hotels_config.get("serper_max_pages_per_hotel", 35))
        min_tr_per_page = 6

        collected: List[ReviewRecord] = []
        hotels_processed = 0

        while len(collected) < max_reviews and self.quota.can_consume(self.quota_key, 1):
            pending = [
                h for h in hotels
                if (h.get("cid") or h.get("fid") or h.get("placeId")) not in done_hotels
            ]
            if not pending:
                before_len = len(hotels)
                hotels = self._discover_batch(queries, cache, batch_size=8)
                pending = [
                    h for h in hotels
                    if (h.get("cid") or h.get("fid") or h.get("placeId")) not in done_hotels
                ]
                if not pending or len(hotels) == before_len and not pending:
                    logger.info("[%s] Tüm otel havuzu tamamlandı.", self.name)
                    break

            for hotel in pending:
                if len(collected) >= max_reviews or not self.quota.can_consume(self.quota_key, 1):
                    break

                hotel_id = hotel.get("cid") or hotel.get("fid") or hotel.get("placeId") or ""
                if not hotel_id or hotel_id in done_hotels:
                    continue
                if self.is_hotel_already_scraped_by_team(
                    cid=str(hotel.get("cid") or ""),
                    fid=str(hotel.get("fid") or ""),
                    place_id=str(hotel.get("placeId") or ""),
                    hotel_name=str(hotel.get("name") or ""),
                    city=str(hotel.get("city") or ""),
                    url=str(hotel.get("url") or ""),
                ):
                    logger.info("[%s] Ekip tarafından daha önce çekilmiş, kredi harcanmadan atlanıyor: %s", self.name, hotel.get("name"))
                    done_hotels.add(hotel_id)
                    continue

                base_body: Dict[str, Any] = {"gl": "tr", "hl": "tr", "sortBy": "newest"}
                if hotel.get("cid"):
                    base_body["cid"] = hotel["cid"]
                elif hotel.get("fid"):
                    base_body["fid"] = hotel["fid"]
                else:
                    base_body["placeId"] = hotel["placeId"]

                next_token = ""
                low_tr_streak = 0
                hotel_batch: List[ReviewRecord] = []

                for page_idx in range(pages_per_hotel):
                    if len(collected) + len(hotel_batch) >= max_reviews:
                        break
                    if not self.quota.can_consume(self.quota_key, 1):
                        logger.warning("[%s] Ücretsiz kota limitine ulaşıldı (%d/%d).", self.name, self.quota.used(self.quota_key), self.quota.limit(self.quota_key))
                        break

                    body = dict(base_body)
                    if next_token:
                        body["nextPageToken"] = next_token

                    try:
                        payload = self.http.post_json(SERPER_REVIEWS_URL, headers=self._headers(), json_body=body)
                        self._consume_credits(int(payload.get("credits", 1)))
                    except QuotaExceededError:
                        break
                    except Exception as exc:
                        logger.error("[%s] %s sayfa %d hatası: %s", self.name, hotel.get("name"), page_idx + 1, exc)
                        break

                    raw_reviews = payload.get("reviews") or []
                    if not raw_reviews:
                        break

                    batch = self.parse_reviews_response(
                        payload,
                        hotel_name=hotel.get("name", ""),
                        city=hotel.get("city", ""),
                        hotel_url=hotel.get("url", ""),
                        turkish_only=turkish_only,
                    )
                    hotel_batch.extend(batch)

                    # Turkish yield guard: avoid wasting credits on foreign-language resorts
                    if turkish_only and len(batch) < min_tr_per_page:
                        low_tr_streak += 1
                        if low_tr_streak >= 2:
                            logger.info(
                                "[%s] %s düşük Türkçe oranı (%d/%d), sonraki otele geçiliyor.",
                                self.name,
                                hotel.get("name"),
                                len(batch),
                                len(raw_reviews),
                            )
                            break
                    else:
                        low_tr_streak = 0

                    next_token = payload.get("nextPageToken") or ""
                    if not next_token:
                        break
                    self.polite_sleep(0.1, 0.25)

                # Incremental flush after every hotel
                if hotel_batch:
                    append_reviews_to_source_csv(
                        self.name,
                        hotel_batch,
                        raw_dir=RAW_DIR,
                        encoding=self.settings.csv_encoding,
                    )
                    collected.extend(hotel_batch)
                    if self.contributor and self.contributor != "anonymous":
                        save_contributor_reviews(
                            self.contributor,
                            self.name,
                            hotel_batch,
                            registry=self.team_registry,
                            contributors_dir=CONTRIBUTORS_DIR,
                            encoding=self.settings.csv_encoding,
                        )
                    if self.team_registry is not None:
                        self.team_registry.register_hotel(
                            contributor=self.contributor,
                            source=self.name,
                            cid=str(hotel.get("cid") or ""),
                            fid=str(hotel.get("fid") or ""),
                            place_id=str(hotel.get("placeId") or ""),
                            hotel_name=str(hotel.get("name") or ""),
                            city=str(hotel.get("city") or ""),
                            url=str(hotel.get("url") or ""),
                            review_count=len(hotel_batch),
                        )
                        if not self.contributor or self.contributor == "anonymous":
                            self.team_registry.register_reviews(hotel_batch, contributor=self.contributor)
                        self.team_registry.save()

                done_hotels.add(hotel_id)
                cache["completed_hotels"] = sorted(done_hotels)
                self.save_cache("serper_hotels.json", cache)
                hotels_processed += 1

                logger.info(
                    "[%s] %s (%s) -> +%d Türkçe yorum | Oturum: %d | Kalan kredi: %d",
                    self.name,
                    hotel.get("name"),
                    hotel.get("city"),
                    len(hotel_batch),
                    len(collected),
                    self.quota.remaining(self.quota_key),
                )

                # Periodically update merged & delivery CSV every 10 hotels
                if hotels_processed % 10 == 0:
                    merge_all_sources(
                        raw_dir=RAW_DIR,
                        merged_dir=MERGED_DIR,
                        encoding=self.settings.csv_encoding,
                        exclude_sources=set(PLAYWRIGHT_SOURCES),
                    )
                    export_delivery_csv(
                        merged_dir=MERGED_DIR,
                        export_dir=EXPORT_DIR,
                        require_rating=True,
                        require_date=True,
                        encoding=self.settings.csv_encoding,
                    )

        return collected[:max_reviews]
