"""Unified ReviewRecord schema, text cleaning, rating normalization, and Turkish detection."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, Optional

CSV_COLUMNS = [
    "review_id",
    "content_hash",
    "source",
    "hotel_name",
    "city",
    "rating",
    "rating_raw",
    "rating_scale",
    "title",
    "text",
    "language",
    "published_date",
    "author",
    "hotel_url",
    "collected_at",
]

_WHITESPACE_RE = re.compile(r"\s+")
_NON_WORD_RE = re.compile(r"[^\w]+", re.UNICODE)
_NON_LATIN_SCRIPT_RE = re.compile(r"[\u0400-\u04FF\u0600-\u06FF\u0370-\u03FF\u0590-\u05FF\u4E00-\u9FFF]")
_TURKISH_SPECIFIC_CHARS = set("çğıİöşüÇĞÖŞÜ")
_ENGLISH_STOPWORDS = {
    "the", "and", "was", "were", "very", "good", "great", "nice", "best",
    "superb", "awesome", "beautiful", "lovely", "amazing", "excellent",
    "friendly", "staff", "room", "rooms", "breakfast", "clean", "view",
    "love", "loved", "with", "for", "this", "that", "from", "have", "had",
    "place", "stay", "stayed", "recommend", "spot", "peaceful", "beach",
    "food", "service", "location", "definitely", "wonderful", "perfect",
}
_TURKISH_COMMON_WORDS = {
    "otel", "otelde", "otelin", "oteli", "oda", "odalar", "odamız", "yemek", "yemekler",
    "kahvaltı", "temiz", "temizlik", "tertemiz", "personel", "personeli", "güler", "yüzlü",
    "havuz", "deniz", "plaj", "konum", "konumu", "hizmet", "tavsiye", "ederim", "ederiz",
    "çok", "cok", "güzel", "guzel", "harika", "mükemmel", "mukemmel", "şahane", "sahane",
    "süper", "super", "muhteşem", "muhtesem", "berbat", "kötü", "kotu", "rezalet",
    "memnun", "kaldık", "kaldım", "bir", "ve", "ama", "fakat", "ancak", "için", "icin",
    "ile", "her", "şey", "sey", "değil", "degil", "var", "yok", "gayet", "oldukça",
    "teşekkür", "teşekkürler", "tesekkurler", "aile", "tatil", "fiyat", "performans",
    "ilgili", "yardımcı", "kesinlikle", "tekrar", "mekan", "yer", "huzurlu", "sakin",
    "nezih", "kaliteli", "rahat", "konforlu", "ilgi", "alaka", "güleryüzlü", "başarılı",
}


def clean_text(value: Any) -> str:
    """Normalize whitespace and strip control characters."""
    if value is None:
        return ""
    text = str(value).replace("\u00a0", " ").replace("\ufeff", "")
    return _WHITESPACE_RE.sub(" ", text).strip()


def normalize_rating(raw_rating: Any, scale: float = 5.0) -> tuple[Optional[float], Optional[float], float]:
    """Convert raw rating into a normalized 1.0-5.0 score.

    Returns (normalized_1_to_5, raw_float, scale).
    """
    if raw_rating is None or raw_rating == "":
        return None, None, scale

    if isinstance(raw_rating, str):
        # Extract first float/int, e.g. "4,5 / 5" or "5 yıldız" or "88"
        match = re.search(r"(\d+(?:[.,]\d+)?)", raw_rating)
        if not match:
            return None, None, scale
        raw_val = float(match.group(1).replace(",", "."))
    else:
        try:
            raw_val = float(raw_rating)
        except (TypeError, ValueError):
            return None, None, scale

    effective_scale = float(scale) if scale and scale > 0 else 5.0
    if raw_val > 5.0 and effective_scale <= 5.0:
        effective_scale = 10.0 if raw_val <= 10.0 else 100.0

    if effective_scale == 5.0:
        norm = raw_val
    else:
        # Linear map [0, scale] -> [1.0, 5.0] for 10/100 scales when > 0
        norm = (raw_val / effective_scale) * 5.0

    norm = max(1.0, min(5.0, round(norm, 2)))
    return norm, round(raw_val, 2), effective_scale


def is_likely_turkish(text: str, declared_lang: str = "") -> bool:
    """Heuristic check for genuine Turkish review text without third-party NLP libraries."""
    lang = (declared_lang or "").strip().lower()
    cleaned = clean_text(text)
    if not cleaned:
        return False

    # Reject Arabic, Cyrillic, Greek, Hebrew, CJK scripts
    if _NON_LATIN_SCRIPT_RE.search(cleaned):
        return False

    words = [w.lower() for w in re.findall(r"[a-zA-ZçğıİöşüÇĞÖŞÜ]+", cleaned)]
    if not words:
        return False

    tr_word_hits = sum(1 for w in words if w in _TURKISH_COMMON_WORDS)
    en_word_hits = sum(1 for w in words if w in _ENGLISH_STOPWORDS)
    has_tr_chars = any(ch in _TURKISH_SPECIFIC_CHARS for ch in cleaned)

    # Reject predominantly English reviews (even if they mention a Turkish dish like 'börek')
    if en_word_hits >= 2 and en_word_hits > tr_word_hits:
        return False
    if len(words) <= 3 and en_word_hits >= 1 and tr_word_hits == 0 and not has_tr_chars:
        return False

    if lang and not lang.startswith("tr"):
        return has_tr_chars and tr_word_hits >= 2

    if has_tr_chars and (tr_word_hits >= 1 or len(words) <= 6):
        return True
    if tr_word_hits >= 2:
        return True
    if len(words) <= 4 and tr_word_hits >= 1:
        return True
    if has_tr_chars and en_word_hits == 0:
        return True
    return False


def compute_content_hash(hotel_name: str, text: str) -> str:
    """Create a stable cross-source deduplication hash from normalized hotel name and review text."""
    norm_hotel = _NON_WORD_RE.sub("", clean_text(hotel_name).lower())
    norm_text = _NON_WORD_RE.sub("", clean_text(text).lower())
    payload = f"{norm_hotel}|{norm_text}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()[:16]


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


@dataclass
class ReviewRecord:
    """Canonical hotel review record shared by all independent collectors."""

    source: str
    hotel_name: str
    text: str
    city: str = ""
    rating: Optional[float] = None
    rating_raw: Optional[float] = None
    rating_scale: float = 5.0
    title: str = ""
    language: str = "tr"
    published_date: str = ""
    author: str = ""
    hotel_url: str = ""
    review_id: str = ""
    content_hash: str = ""
    collected_at: str = field(default_factory=utc_now_iso)

    def __post_init__(self) -> None:
        self.source = clean_text(self.source)
        self.hotel_name = clean_text(self.hotel_name)
        self.city = clean_text(self.city)
        self.title = clean_text(self.title)
        self.text = clean_text(self.text)
        self.language = clean_text(self.language).lower() or "tr"
        self.published_date = clean_text(self.published_date)
        self.author = clean_text(self.author)
        self.hotel_url = clean_text(self.hotel_url)

        if self.rating_raw is None and self.rating is not None:
            norm, raw, scale = normalize_rating(self.rating, self.rating_scale)
            self.rating = norm
            self.rating_raw = raw
            self.rating_scale = scale
        elif self.rating_raw is not None:
            norm, raw, scale = normalize_rating(self.rating_raw, self.rating_scale)
            self.rating = norm
            self.rating_raw = raw
            self.rating_scale = scale

        if not self.content_hash:
            self.content_hash = compute_content_hash(self.hotel_name, self.text)

        if not self.review_id:
            seed = f"{self.source}|{self.content_hash}|{self.published_date}".encode("utf-8")
            self.review_id = f"{self.source}_{hashlib.sha256(seed).hexdigest()[:12]}"

    def to_csv_row(self) -> Dict[str, Any]:
        return {
            "review_id": self.review_id,
            "content_hash": self.content_hash,
            "source": self.source,
            "hotel_name": self.hotel_name,
            "city": self.city,
            "rating": "" if self.rating is None else self.rating,
            "rating_raw": "" if self.rating_raw is None else self.rating_raw,
            "rating_scale": self.rating_scale,
            "title": self.title,
            "text": self.text,
            "language": self.language,
            "published_date": self.published_date,
            "author": self.author,
            "hotel_url": self.hotel_url,
            "collected_at": self.collected_at,
        }

    def richness_score(self) -> int:
        """Score metadata completeness so cross-source merge keeps the richest duplicate."""
        score = 0
        if self.rating is not None:
            score += 3
        if self.published_date:
            score += 2
        if self.title:
            score += 1
        if self.city:
            score += 1
        if self.hotel_url:
            score += 1
        if self.author:
            score += 1
        return score
