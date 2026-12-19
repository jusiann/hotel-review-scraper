"""Configurable polite JSON endpoint collector for local Turkish hotel review sources.

No API key required. Respects robots.txt and configurable delays, supports page-based
pagination, dot-path JSON extraction, and resumable checkpoints for large-scale collection.
"""

from __future__ import annotations

import json
import logging
import urllib.parse
import urllib.robotparser
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.collectors.base import BaseCollector
from src.config import DEFAULT_LOCAL_TARGETS_CONFIG
from src.models import ReviewRecord

logger = logging.getLogger(__name__)


def extract_dot_path(obj: Any, path: str) -> Any:
    """Resolve a dotted path like 'data.reviews' or 'user.name' safely."""
    if not path:
        return obj
    current = obj
    for part in path.split("."):
        if isinstance(current, dict):
            current = current.get(part)
        elif isinstance(current, list) and part.isdigit():
            idx = int(part)
            current = current[idx] if 0 <= idx < len(current) else None
        else:
            return None
        if current is None:
            return None
    return current


def is_allowed_by_robots(url: str, user_agent: str = "HotelReviewerTR") -> bool:
    """Check robots.txt politely before fetching from a local web endpoint."""
    parsed = urllib.parse.urlparse(url)
    if not parsed.scheme or not parsed.netloc:
        return False
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    rp = urllib.robotparser.RobotFileParser()
    rp.set_url(robots_url)
    try:
        rp.read()
        return rp.can_fetch(user_agent, url)
    except Exception:
        # If robots.txt is unreachable, do not crash; caller controls rate-limiting
        return True


class LocalJsonCollector(BaseCollector):
    """Collects Turkish hotel reviews from configurable JSON endpoints defined in config/local_targets.json."""

    name = "local_json"
    quota_key = ""
    quota_unit = "yorum"
    description = "Yerel Türkçe otel siteleri için yapılandırılabilir JSON endpoint toplayıcı"
    free_tier_info = "API anahtarı gerektirmez (robots.txt + hız limitli)"

    def __init__(self, *args: Any, targets_path: Path = DEFAULT_LOCAL_TARGETS_CONFIG, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.targets_path = targets_path

    def _load_targets(self) -> List[Dict[str, Any]]:
        if not self.targets_path.exists():
            return []
        try:
            data = json.loads(self.targets_path.read_text(encoding="utf-8"))
            targets = data.get("json_targets", [])
            return [t for t in targets if isinstance(t, dict) and t.get("enabled", False)]
        except (OSError, json.JSONDecodeError) as exc:
            logger.error("[%s] %s okunamadı: %s", self.name, self.targets_path, exc)
            return []

    def is_configured(self) -> bool:
        return len(self._load_targets()) > 0

    def parse_page_items(
        self,
        payload: Any,
        target: Dict[str, Any],
        turkish_only: bool = True,
    ) -> List[ReviewRecord]:
        items_path = target.get("items_path", "")
        raw_items = extract_dot_path(payload, items_path)
        if not isinstance(raw_items, list):
            return []

        fields = target.get("fields") or {}
        scale = float(target.get("rating_scale", 5.0))
        source_tag = target.get("source_tag") or self.name
        hotel_default = target.get("hotel_name", "")
        city_default = target.get("city", "")
        hotel_url_default = target.get("hotel_url", "")

        records: List[ReviewRecord] = []
        for item in raw_items:
            if not isinstance(item, dict):
                continue
            text = extract_dot_path(item, fields.get("text", "text")) or ""
            rating_raw = extract_dot_path(item, fields.get("rating", "rating"))
            date_val = extract_dot_path(item, fields.get("date", "date")) or ""
            title = extract_dot_path(item, fields.get("title", "title")) or ""
            author = extract_dot_path(item, fields.get("author", "author")) or ""
            hotel_name = extract_dot_path(item, fields.get("hotel_name", "")) or hotel_default
            city = extract_dot_path(item, fields.get("city", "")) or city_default
            raw_id = extract_dot_path(item, fields.get("id", "id"))

            rec = ReviewRecord(
                source=source_tag,
                hotel_name=str(hotel_name),
                city=str(city),
                rating_raw=rating_raw,
                rating_scale=scale,
                title=str(title),
                text=str(text),
                language="tr",
                published_date=str(date_val),
                author=str(author),
                hotel_url=str(hotel_url_default),
                review_id=f"{source_tag}_{raw_id}" if raw_id else "",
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
        targets = self._load_targets()
        if not targets:
            logger.info(
                "[%s] config/local_targets.json içinde enabled=true olan JSON hedefi yok, atlanıyor.",
                self.name,
            )
            return []

        checkpoint = self.load_cache("local_json_checkpoint.json")
        collected: List[ReviewRecord] = []

        for target in targets:
            if len(collected) >= max_reviews:
                break
            url_template = target.get("url_template", "").strip()
            target_id = target.get("id") or url_template
            if not url_template:
                continue

            respect_robots = bool(target.get("respect_robots", True))
            start_page = int(checkpoint.get(target_id, target.get("start_page", 1)))
            max_pages = int(target.get("max_pages", 20))
            delay = float(target.get("delay_seconds", max(2.0, self.settings.min_delay_seconds)))
            headers = target.get("headers") or {}

            for page in range(start_page, start_page + max_pages):
                if len(collected) >= max_reviews:
                    break
                page_url = url_template.format(page=page)
                if respect_robots and not is_allowed_by_robots(page_url):
                    logger.warning("[%s] robots.txt izin vermiyor, atlanıyor: %s", self.name, page_url)
                    break

                try:
                    payload = self.http.get_json(page_url, headers=headers)
                except Exception as exc:
                    logger.error("[%s] %s sayfa %d hatası: %s", self.name, target_id, page, exc)
                    break

                batch = self.parse_page_items(payload, target, turkish_only=turkish_only)
                if not batch:
                    logger.info("[%s] %s sayfa %d boş döndü, hedef tamamlandı.", self.name, target_id, page)
                    break

                collected.extend(batch)
                checkpoint[target_id] = page + 1
                self.save_cache("local_json_checkpoint.json", checkpoint)
                logger.info("[%s] %s sayfa %d -> +%d yorum (toplam: %d)", self.name, target_id, page, len(batch), len(collected))
                self.polite_sleep(delay, delay + 1.5)

        return collected[:max_reviews]
