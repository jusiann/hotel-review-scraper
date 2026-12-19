"""Zero-key public Hugging Face CSV stream collector for Turkish hotel reviews.

Streams 'train.csv' directly over HTTPS from 'opdullah/turkish-google-maps-reviews'
(838k+ Turkish Google Maps reviews collected 2025-07-24, no API key or signup required)
and filters strictly for hotel/accommodation places (Otel, Hotel, Resort, Pansiyon, etc.).
Also converts Turkish relative dates (e.g. '2 hafta önce') relative to collection date
(2025-07-24) into clean ISO dates (YYYY-MM-DD) for the delivery CSV.
"""

from __future__ import annotations

import csv
import io
import logging
import re
import urllib.request
from datetime import date, timedelta
from typing import Any, Dict, List

from src.collectors.base import BaseCollector
from src.models import ReviewRecord

logger = logging.getLogger(__name__)

DEFAULT_DATASET = "opdullah/turkish-google-maps-reviews"
DEFAULT_CSV_URL = "https://huggingface.co/datasets/opdullah/turkish-google-maps-reviews/resolve/main/train.csv"
COLLECTION_REF_DATE = date(2025, 7, 24)

HOTEL_CATEGORY_KEYWORDS = (
    "otel",
    "hotel",
    "resort",
    "pansiyon",
    "apart",
    "hostel",
    "motel",
    "tatil köyü",
    "tatil koyu",
    "konaklama",
    "lodging",
    "bungalov",
    "bungalow",
    "termal",
    "misafirhane",
    "öğretmenevi",
    "ogretmenevi",
    "polisevi",
)

HOTEL_NAME_KEYWORDS = ("otel", "hotel", "resort", "pansiyon", "suites", "suite", "hostel", "motel")

_REL_DATE_RE = re.compile(
    r"(?:(\d+|bir)\s+)?(saniye|dakika|saat|gün|gun|hafta|ay|yıl|yil)\s+önce",
    re.IGNORECASE,
)


def parse_turkish_relative_date(raw_date: str, ref_date: date = COLLECTION_REF_DATE) -> str:
    """Convert Turkish relative date strings like '2 hafta önce' to YYYY-MM-DD."""
    text = (raw_date or "").strip()
    if not text:
        return ""
    # Already ISO-like?
    if re.match(r"^\d{4}-\d{2}-\d{2}", text):
        return text[:10]

    match = _REL_DATE_RE.search(text.lower())
    if not match:
        return text

    qty_raw, unit = match.group(1), match.group(2)
    qty = 1 if (not qty_raw or qty_raw == "bir") else int(qty_raw)

    if unit in ("saniye", "dakika", "saat"):
        dt = ref_date
    elif unit in ("gün", "gun"):
        dt = ref_date - timedelta(days=qty)
    elif unit == "hafta":
        dt = ref_date - timedelta(days=qty * 7)
    elif unit == "ay":
        dt = ref_date - timedelta(days=qty * 30)
    elif unit in ("yıl", "yil"):
        dt = ref_date - timedelta(days=qty * 365)
    else:
        return text
    return dt.isoformat()


NON_HOTEL_CATEGORIES = (
    "kafe", "cafe", "restoran", "restaurant", "bar", "pastane",
    "kahve", "lokanta", "kebap", "hastane", "market", "eczane",
)


def is_hotel_row(row: Dict[str, Any]) -> bool:
    """Return True if a Google Maps place row genuinely belongs to a hotel/accommodation category."""
    cat = str(row.get("place_category") or "").lower()
    types_raw = row.get("place_category_types")
    types_str = (
        " ".join(str(x).lower() for x in types_raw)
        if isinstance(types_raw, list)
        else str(types_raw or "").lower()
    )

    # Primary category explicitly indicates hotel/accommodation
    if any(kw in cat for kw in HOTEL_CATEGORY_KEYWORDS):
        return True

    # Reject venues whose primary category is purely food/hospital/retail
    if any(bad in cat for bad in NON_HOTEL_CATEGORIES):
        return False

    return any(kw in types_str for kw in HOTEL_CATEGORY_KEYWORDS)


class HuggingFaceTurkishGmapsHotelsCollector(BaseCollector):
    """Streams Turkish hotel reviews directly from Hugging Face public CSV (no API key)."""

    name = "hf_gmaps_hotels"
    quota_key = ""
    quota_unit = "yorum"
    description = "Hugging Face Public CSV Stream (opdullah/turkish-google-maps-reviews — otel filtresi)"
    free_tier_info = "100% ÜCRETSİZ — API anahtarı ve üyelik GEREKMEZ!"

    def is_configured(self) -> bool:
        return True

    def parse_row(self, row: Dict[str, Any], row_idx: int, turkish_only: bool = True) -> ReviewRecord | None:
        if not is_hotel_row(row):
            return None
        text = str(row.get("review_text") or "")
        rating = row.get("review_rating")
        raw_date = str(row.get("review_date") or "")
        iso_date = parse_turkish_relative_date(raw_date)
        hotel_name = str(row.get("place_name") or "")
        city = str(row.get("city") or "")

        rec = ReviewRecord(
            source=self.name,
            hotel_name=hotel_name,
            city=city,
            rating=rating,
            rating_scale=5.0,
            text=text,
            language="tr",
            published_date=iso_date,
            review_id=f"hf_gmaps_{row_idx}",
        )
        return rec if self.filter_record(rec, turkish_only) else None

    def parse_rows(self, payload: Dict[str, Any], turkish_only: bool = True) -> List[ReviewRecord]:
        """Parse either Datasets Server JSON wrapper or raw row dicts."""
        records: List[ReviewRecord] = []
        for idx, entry in enumerate(payload.get("rows") or []):
            row = entry.get("row") if isinstance(entry, dict) and "row" in entry else entry
            row_idx = entry.get("row_idx", idx) if isinstance(entry, dict) else idx
            if not isinstance(row, dict):
                continue
            rec = self.parse_row(row, int(row_idx), turkish_only=turkish_only)
            if rec is not None:
                records.append(rec)
        return records

    def collect(
        self,
        hotels_config: Dict[str, Any],
        *,
        max_reviews: int = 5000,
        turkish_only: bool = True,
    ) -> List[ReviewRecord]:
        csv_url = str(hotels_config.get("hf_gmaps_csv_url", DEFAULT_CSV_URL))
        checkpoint = self.load_cache("hf_gmaps_stream_checkpoint.json")
        start_row = int(checkpoint.get("last_row_idx", 0))

        logger.info(
            "[%s] Hugging Face CSV akışı başlatılıyor (başlangıç satırı: %d, hedef: %d otel yorumu)...",
            self.name,
            start_row,
            max_reviews,
        )

        req = urllib.request.Request(
            csv_url,
            headers={"User-Agent": "HotelReviewerTR/1.0 (+research-dataset-collector)"},
        )

        collected: List[ReviewRecord] = []
        scanned = 0
        last_idx = start_row

        with urllib.request.urlopen(req, timeout=max(60, self.settings.request_timeout)) as resp:
            text_stream = io.TextIOWrapper(resp, encoding="utf-8", errors="replace", newline="")
            reader = csv.DictReader(text_stream)
            for row_idx, row in enumerate(reader):
                if row_idx < start_row:
                    continue
                scanned += 1
                last_idx = row_idx + 1
                rec = self.parse_row(row, row_idx, turkish_only=turkish_only)
                if rec is not None:
                    collected.append(rec)
                    if len(collected) % 500 == 0:
                        logger.info(
                            "[%s] %d satır tarandı -> %d Türkçe otel yorumu bulundu...",
                            self.name,
                            scanned,
                            len(collected),
                        )
                    if len(collected) >= max_reviews:
                        break

        checkpoint["last_row_idx"] = last_idx
        self.save_cache("hf_gmaps_stream_checkpoint.json", checkpoint)
        logger.info(
            "[%s] Tamamlandı: %d satır tarandı, %d Türkçe otel yorumu toplandı (son indeks: %d).",
            self.name,
            scanned,
            len(collected),
            last_idx,
        )
        return collected
