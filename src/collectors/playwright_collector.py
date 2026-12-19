"""Polite Playwright-based collectors (Google Maps Turkish public web + configurable CSS targets).

Features:
- Kept strictly separate from API CSV outputs (writes to data/raw/playwright_gmaps.csv and
  data/export/playwright_otel_yorumlari.csv unless --include-playwright is passed).
- Per-hotel checkpointing (data/cache/playwright_gmaps_checkpoint.json) for safe resume.
- Incremental disk flush after every hotel so no progress is lost on interruption.
- Converts Turkish relative dates ('2 hafta önce') to ISO dates (YYYY-MM-DD).

Requires optional dependency:
    pip install playwright
    playwright install chromium
"""

from __future__ import annotations

import json
import logging
import re
from datetime import date
from pathlib import Path
from typing import Any, Dict, List

from src.collectors.base import BaseCollector
from src.collectors.hf_gmaps_hotels_collector import parse_turkish_relative_date
from src.collectors.local_json_collector import is_allowed_by_robots
from src.config import DEFAULT_LOCAL_TARGETS_CONFIG, EXPORT_DIR, RAW_DIR
from src.models import ReviewRecord
from src.storage import append_reviews_to_source_csv, export_delivery_csv, source_csv_path

logger = logging.getLogger(__name__)


def _playwright_available() -> bool:
    try:
        import playwright.sync_api  # noqa: F401
        return True
    except ImportError:
        return False


class PlaywrightGoogleMapsCollector(BaseCollector):
    """Zero-API-key polite browser collector for Turkish hotel reviews on Google Maps."""

    name = "playwright_gmaps"
    quota_key = ""
    quota_unit = "yorum"
    description = "Playwright ile kontrollü Google Maps Türkçe yorum toplayıcı (API anahtarsız, AYRI CSV)"
    free_tier_info = "API anahtarı gerektirmez — AYRI CSV (playwright_otel_yorumlari.csv)"

    def is_configured(self) -> bool:
        return _playwright_available()

    @staticmethod
    def _parse_star_label(label: str) -> float | None:
        match = re.search(r"(\d+(?:[.,]\d+)?)", label or "")
        if not match:
            return None
        try:
            return float(match.group(1).replace(",", "."))
        except ValueError:
            return None

    def _discover_hotel_urls(self, page: Any, queries: List[Dict[str, str]], cache: Dict[str, Any]) -> List[Dict[str, str]]:
        """Discover Turkish hotel Google Maps URLs by scrolling search results for each query."""
        discovered: List[Dict[str, str]] = list(cache.get("discovered_hotels", []))
        known_urls = {h.get("url") for h in discovered if h.get("url")}
        done_queries = set(cache.get("discovered_queries", []))

        for item in queries:
            query = item.get("query", "").strip()
            city = item.get("city", "").strip()
            if not query or query in done_queries:
                continue

            logger.info("[%s] Otel listesi keşfediliyor: %s", self.name, query)
            search_url = f"https://www.google.com/maps/search/{query.replace(' ', '+')}?hl=tr"
            try:
                page.goto(search_url, wait_until="domcontentloaded", timeout=30000)
                self.polite_sleep(2.5, 3.5)

                # Scroll search results feed (role='feed') to load 30-80+ hotels per query
                feed = page.locator("div[role='feed']").first
                prev_cnt = 0
                for _ in range(8):
                    try:
                        if feed.is_visible(timeout=1500):
                            feed.evaluate("el => { el.scrollTop = el.scrollHeight; }")
                        else:
                            break
                    except Exception:
                        break
                    self.polite_sleep(1.0, 1.8)
                    cnt = page.locator("a.hfpxzc").count()
                    if cnt == prev_cnt:
                        break
                    prev_cnt = cnt

                links = page.evaluate(
                    """() => Array.from(document.querySelectorAll('a.hfpxzc')).map(a => ({
                        name: a.getAttribute('aria-label') || '',
                        url: a.href || ''
                    })).filter(x => x.url && x.url.includes('/maps/place/'))"""
                )
                added_here = 0
                for entry in links:
                    url = entry["url"]
                    if url in known_urls:
                        continue
                    known_urls.add(url)
                    discovered.append({"name": entry["name"], "city": city, "url": url})
                    added_here += 1

                done_queries.add(query)
                cache["discovered_queries"] = sorted(done_queries)
                cache["discovered_hotels"] = discovered
                self.save_cache("playwright_gmaps_checkpoint.json", cache)
                logger.info("[%s] %s -> +%d yeni otel bulundu (toplam keşfedilen: %d)", self.name, query, added_here, len(discovered))
            except Exception as exc:
                logger.error("[%s] Otel keşfi hatası (%s): %s", self.name, query, exc)

        return discovered

    def collect(
        self,
        hotels_config: Dict[str, Any],
        *,
        max_reviews: int = 200,
        turkish_only: bool = True,
        user_data_dir: str = "",
        discover_more: bool = True,
    ) -> List[ReviewRecord]:
        if not self.is_configured():
            logger.info(
                "[%s] Playwright kurulu değil. Kurmak için: pip install playwright && playwright install chromium",
                self.name,
            )
            return []

        from playwright.sync_api import sync_playwright

        per_hotel = max(10, int(hotels_config.get("playwright_reviews_per_hotel", 60)))
        checkpoint = self.load_cache("playwright_gmaps_checkpoint.json")
        done_hotels = set(checkpoint.get("completed_hotels", []))

        # Combine static hotel_names + previously discovered hotels
        targets: List[Dict[str, str]] = []
        for item in hotels_config.get("hotel_names", []):
            if isinstance(item, dict):
                targets.append(
                    {
                        "key": item.get("query") or item.get("name", ""),
                        "name": item.get("name") or item.get("query", ""),
                        "city": item.get("city", ""),
                        "url": item.get("url", ""),
                    }
                )
        for item in checkpoint.get("discovered_hotels", []):
            targets.append(
                {
                    "key": item.get("url") or item.get("name", ""),
                    "name": item.get("name", ""),
                    "city": item.get("city", ""),
                    "url": item.get("url", ""),
                }
            )

        collected: List[ReviewRecord] = []
        today = date.today()
        ua = (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
        )

        with sync_playwright() as p:
            browser = None
            if user_data_dir:
                context = p.chromium.launch_persistent_context(
                    user_data_dir=user_data_dir,
                    headless=self.settings.playwright_headless,
                    locale="tr-TR",
                    viewport={"width": 1280, "height": 900},
                    user_agent=ua,
                )
                page = context.pages[0] if context.pages else context.new_page()
            else:
                browser = p.chromium.launch(headless=self.settings.playwright_headless)
                context = browser.new_context(
                    locale="tr-TR",
                    viewport={"width": 1280, "height": 900},
                    user_agent=ua,
                )
                page = context.new_page()

            # Block only heavy media/video to keep Google Maps SPA rendering reliable
            context.route(
                "**/*",
                lambda route: route.abort()
                if route.request.resource_type == "media"
                else route.continue_(),
            )

            try:
                # Auto-discover hundreds/thousands of Turkish hotels from search_queries in batches
                queries_list = list(hotels_config.get("search_queries", []))
                remaining_targets = [t for t in targets if t["key"] and t["key"] not in done_hotels]
                if discover_more and len(remaining_targets) < 150:
                    # Discover in batches of up to 15 queries at a time so we start saving reviews fast!
                    unsearched = [
                        q for q in queries_list
                        if q.get("query", "").strip() not in set(checkpoint.get("discovered_queries", []))
                    ][:15]
                    if unsearched:
                        newly = self._discover_hotel_urls(page, unsearched, checkpoint)
                        seen_keys = {t["key"] for t in targets}
                        for item in newly:
                            k = item.get("url") or item.get("name", "")
                            if k and k not in seen_keys:
                                seen_keys.add(k)
                                targets.append(
                                    {
                                        "key": k,
                                        "name": item.get("name", ""),
                                        "city": item.get("city", ""),
                                        "url": item.get("url", ""),
                                    }
                                )

                hotels_processed = 0
                target_idx = 0
                while target_idx < len(targets) and len(collected) < max_reviews:
                    item = targets[target_idx]
                    target_idx += 1

                    hotel_key = item["key"]
                    hotel_query = item["name"]
                    city = item["city"]
                    direct_url = item.get("url", "")
                    if not hotel_key or hotel_key in done_hotels:
                        continue
                    if self.is_hotel_already_scraped_by_team(
                        hotel_name=hotel_query,
                        city=city,
                        url=direct_url,
                    ):
                        logger.info("[%s] Ekip tarafından daha önce çekilmiş, atlanıyor: %s", self.name, hotel_query)
                        done_hotels.add(hotel_key)
                        continue

                    logger.info("[%s] Google Maps açılıyor (%d/%d): %s", self.name, target_idx, len(targets), hotel_query)
                    if direct_url:
                        sep = "&" if "?" in direct_url else "?"
                        target_url = direct_url if "hl=tr" in direct_url else f"{direct_url}{sep}hl=tr"
                    else:
                        target_url = f"https://www.google.com/maps/search/{hotel_query.replace(' ', '+')}?hl=tr"
                    hotel_batch: List[ReviewRecord] = []

                    try:
                        page.goto(target_url, wait_until="domcontentloaded", timeout=30000)
                        self.polite_sleep(1.5, 2.5)

                        # Accept consent banner if shown
                        for consent_text in ("Tümünü kabul et", "Kabul et", "Accept all"):
                            btn = page.locator(f"button:has-text('{consent_text}')").first
                            try:
                                if btn.is_visible(timeout=600):
                                    btn.click()
                                    self.polite_sleep(1.0, 1.5)
                                    break
                            except Exception:
                                pass

                        # If search returned a list of places, click the first result
                        if not direct_url:
                            first_result = page.locator("a.hfpxzc").first
                            try:
                                first_result.wait_for(state="visible", timeout=3500)
                                first_result.click()
                                self.polite_sleep(1.5, 2.5)
                            except Exception:
                                pass

                        # Open the "Yorumlar" tab (use wait_for, since is_visible does not wait)
                        reviews_tab = page.locator("button[role='tab']:has-text('Yorumlar')").first
                        try:
                            reviews_tab.wait_for(state="visible", timeout=8000)
                        except Exception:
                            logger.warning("[%s] Yorumlar sekmesi bulunamadı: %s", self.name, hotel_query)
                            done_hotels.add(hotel_key)
                            checkpoint["completed_hotels"] = sorted(done_hotels)
                            self.save_cache("playwright_gmaps_checkpoint.json", checkpoint)
                            continue
                        reviews_tab.click()
                        try:
                            page.locator("div.jftiEf").first.wait_for(state="visible", timeout=6000)
                        except Exception:
                            self.polite_sleep(1.5, 2.2)

                        # Handle Google Maps 5-review anonymous hotel cap vs signed-in deep scrolling
                        anon_capped = False
                        more_revs_btn = page.locator("button:has-text('Diğer yorumları göster')").first
                        if not user_data_dir:
                            # Anonymous session: skip sign-in modal popup & redundant scroll wait
                            anon_capped = more_revs_btn.count() > 0
                        else:
                            try:
                                more_revs_btn.wait_for(state="visible", timeout=1500)
                                more_revs_btn.click()
                                self.polite_sleep(1.5, 2.2)
                                close_modal = page.locator("button:has-text('Kapat')").first
                                try:
                                    close_modal.wait_for(state="visible", timeout=1200)
                                    close_modal.click()
                                    anon_capped = True
                                except Exception:
                                    pass
                            except Exception:
                                pass

                        # Skip redundant scrolling/sorting when anonymous mode is capped at 5 reviews
                        if not anon_capped:
                            try:
                                sort_btn = page.locator("button[aria-label*='Sırala']").first
                                if sort_btn.is_visible(timeout=1000):
                                    sort_btn.click()
                                    self.polite_sleep(0.5, 0.9)
                                    newest_opt = page.locator("div[role='menuitemradio']:has-text('En yeni')").first
                                    if newest_opt.is_visible(timeout=1000):
                                        newest_opt.click()
                                        self.polite_sleep(1.2, 2.0)
                            except Exception:
                                pass

                            max_scrolls = max(10, per_hotel // 4)
                            prev_cards = 0
                            stagnant_scrolls = 0
                            target_for_hotel = min(per_hotel, max_reviews - len(collected))

                            for _ in range(max_scrolls):
                                try:
                                    scrolled = page.evaluate(
                                        """() => {
                                            const c = document.querySelector('div.jftiEf');
                                            let el = c ? c.parentElement : null;
                                            while (el) {
                                                if (el.scrollHeight > el.clientHeight + 20) {
                                                    el.scrollTop = el.scrollHeight;
                                                    return true;
                                                }
                                                el = el.parentElement;
                                            }
                                            return false;
                                        }"""
                                    )
                                    if not scrolled:
                                        page.mouse.wheel(0, 2500)
                                except Exception:
                                    page.mouse.wheel(0, 2500)
                                self.polite_sleep(0.9, 1.5)

                                cards_count = page.locator("div.jftiEf").count()
                                if cards_count >= target_for_hotel:
                                    break
                                if cards_count == prev_cards:
                                    stagnant_scrolls += 1
                                    if stagnant_scrolls >= 3:
                                        break
                                else:
                                    stagnant_scrolls = 0
                                    prev_cards = cards_count
                        else:
                            target_for_hotel = min(per_hotel, max_reviews - len(collected))

                        hotel_title = hotel_query
                        try:
                            h1 = page.locator("h1.DUwDvf").first
                            if h1.is_visible(timeout=1500):
                                hotel_title = h1.inner_text().strip() or hotel_query
                        except Exception:
                            pass

                        current_url = page.url
                        cards = page.locator("div.jftiEf")
                        count = min(cards.count(), target_for_hotel)

                        for idx in range(count):
                            if len(collected) + len(hotel_batch) >= max_reviews:
                                break
                            card = cards.nth(idx)

                            # Expand truncated review text inside this specific card ("Diğer" / "Daha fazla")
                            try:
                                more_btn = card.locator("button.w8nwRe.kyuRq").first
                                if more_btn.count():
                                    more_btn.evaluate("el => el.click()")
                                    page.wait_for_timeout(150)
                            except Exception:
                                pass

                            text_el = card.locator("span.wiI7pd").first
                            text = text_el.inner_text().strip() if text_el.count() else ""
                            if not text:
                                continue

                            # Hotels show '5/5' in span.fzvQIb; general places use aria-label in span.kvMYJc
                            rating = None
                            hotel_score_el = card.locator("span.fzvQIb").first
                            if hotel_score_el.count():
                                rating = self._parse_star_label(hotel_score_el.inner_text().strip())
                            if rating is None:
                                star_el = card.locator("span.kvMYJc").first
                                star_label = star_el.get_attribute("aria-label") if star_el.count() else ""
                                rating = self._parse_star_label(star_label or "")

                            # Hotels show 'Google (bir hafta önce)' in span.xRkPPb; general places use span.rsqaWe
                            raw_date = ""
                            hotel_date_el = card.locator("span.xRkPPb").first
                            if hotel_date_el.count():
                                raw_date = hotel_date_el.inner_text().strip()
                            if not raw_date:
                                date_el = card.locator("span.rsqaWe").first
                                raw_date = date_el.inner_text().strip() if date_el.count() else ""
                            pub_date = parse_turkish_relative_date(raw_date, ref_date=today)

                            author_el = card.locator("div.d4r55").first
                            author = author_el.inner_text().strip() if author_el.count() else ""

                            rec = ReviewRecord(
                                source=self.name,
                                hotel_name=hotel_title,
                                city=city,
                                rating=rating,
                                rating_scale=5.0,
                                text=text,
                                language="tr",
                                published_date=pub_date,
                                author=author,
                                hotel_url=current_url,
                            )
                            if self.filter_record(rec, turkish_only):
                                hotel_batch.append(rec)

                        # Incremental flush & checkpoint after each hotel
                        if hotel_batch:
                            append_reviews_to_source_csv(
                                self.name,
                                hotel_batch,
                                raw_dir=RAW_DIR,
                                encoding=self.settings.csv_encoding,
                            )
                            collected.extend(hotel_batch)

                        done_hotels.add(hotel_key)
                        checkpoint["completed_hotels"] = sorted(done_hotels)
                        self.save_cache("playwright_gmaps_checkpoint.json", checkpoint)
                        hotels_processed += 1

                        # Periodically refresh the separate delivery CSV & discover more hotels if queue runs low
                        if hotels_processed % 15 == 0:
                            pw_raw = source_csv_path(self.name, RAW_DIR)
                            if pw_raw.exists():
                                export_delivery_csv(
                                    source_path=pw_raw,
                                    export_dir=EXPORT_DIR,
                                    filename="playwright_otel_yorumlari.csv",
                                    require_rating=True,
                                    require_date=True,
                                    encoding=self.settings.csv_encoding,
                                )

                        if discover_more and target_idx >= len(targets) and len(collected) < max_reviews:
                            unsearched = [
                                q for q in queries_list
                                if q.get("query", "").strip() not in set(checkpoint.get("discovered_queries", []))
                            ][:15]
                            if unsearched:
                                newly = self._discover_hotel_urls(page, unsearched, checkpoint)
                                seen_keys = {t["key"] for t in targets}
                                for n_item in newly:
                                    k = n_item.get("url") or n_item.get("name", "")
                                    if k and k not in seen_keys:
                                        seen_keys.add(k)
                                        targets.append(
                                            {
                                                "key": k,
                                                "name": n_item.get("name", ""),
                                                "city": n_item.get("city", ""),
                                                "url": n_item.get("url", ""),
                                            }
                                        )

                        logger.info(
                            "[%s] %s -> +%d Türkçe yorum (oturum toplamı: %d)",
                            self.name,
                            hotel_title,
                            len(hotel_batch),
                            len(collected),
                        )
                    except Exception as exc:
                        logger.error("[%s] %s hatası: %s", self.name, hotel_query, exc)
                        continue
            finally:
                context.close()
                if browser is not None:
                    browser.close()

        return collected[:max_reviews]


class PlaywrightCssCollector(BaseCollector):
    """Generic polite Playwright collector driven by CSS selectors in config/local_targets.json."""

    name = "playwright_css"
    quota_key = ""
    quota_unit = "yorum"
    description = "Yerel Türkçe otel siteleri için CSS seçicili Playwright toplayıcı (AYRI CSV)"
    free_tier_info = "API anahtarı gerektirmez — AYRI CSV (robots.txt + hız limitli)"

    def __init__(self, *args: Any, targets_path: Path = DEFAULT_LOCAL_TARGETS_CONFIG, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.targets_path = targets_path

    def _load_targets(self) -> List[Dict[str, Any]]:
        if not self.targets_path.exists():
            return []
        try:
            data = json.loads(self.targets_path.read_text(encoding="utf-8"))
            targets = data.get("playwright_css_targets", [])
            return [t for t in targets if isinstance(t, dict) and t.get("enabled", False)]
        except (OSError, json.JSONDecodeError):
            return []

    def is_configured(self) -> bool:
        return _playwright_available() and len(self._load_targets()) > 0

    def collect(
        self,
        hotels_config: Dict[str, Any],
        *,
        max_reviews: int = 200,
        turkish_only: bool = True,
    ) -> List[ReviewRecord]:
        targets = self._load_targets()
        if not _playwright_available() or not targets:
            logger.info("[%s] Playwright veya etkin CSS hedefi yok, atlanıyor.", self.name)
            return []

        from playwright.sync_api import sync_playwright

        collected: List[ReviewRecord] = []
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=self.settings.playwright_headless)
            context = browser.new_context(locale="tr-TR")
            page = context.new_page()

            try:
                for target in targets:
                    if len(collected) >= max_reviews:
                        break
                    url_template = target.get("url_template", "").strip()
                    sel = target.get("selectors") or {}
                    card_sel = sel.get("card", "")
                    if not url_template or not card_sel:
                        continue

                    start_page = int(target.get("start_page", 1))
                    max_pages = int(target.get("max_pages", 10))
                    delay = float(target.get("delay_seconds", 3.0))
                    scale = float(target.get("rating_scale", 5.0))
                    source_tag = target.get("source_tag") or self.name

                    for pg in range(start_page, start_page + max_pages):
                        if len(collected) >= max_reviews:
                            break
                        url = url_template.format(page=pg)
                        if target.get("respect_robots", True) and not is_allowed_by_robots(url):
                            logger.warning("[%s] robots.txt engeli: %s", self.name, url)
                            break

                        try:
                            page.goto(url, wait_until="domcontentloaded", timeout=30000)
                            self.polite_sleep(delay, delay + 1.5)
                        except Exception as exc:
                            logger.error("[%s] %s yükleme hatası: %s", self.name, url, exc)
                            break

                        cards = page.locator(card_sel)
                        card_count = cards.count()
                        if card_count == 0:
                            break

                        for idx in range(card_count):
                            if len(collected) >= max_reviews:
                                break
                            card = cards.nth(idx)
                            text = card.locator(sel["text"]).first.inner_text().strip() if sel.get("text") and card.locator(sel["text"]).count() else ""
                            rating_raw = card.locator(sel["rating"]).first.inner_text().strip() if sel.get("rating") and card.locator(sel["rating"]).count() else None
                            pub_date = card.locator(sel["date"]).first.inner_text().strip() if sel.get("date") and card.locator(sel["date"]).count() else ""
                            title = card.locator(sel["title"]).first.inner_text().strip() if sel.get("title") and card.locator(sel["title"]).count() else ""
                            author = card.locator(sel["author"]).first.inner_text().strip() if sel.get("author") and card.locator(sel["author"]).count() else ""

                            rec = ReviewRecord(
                                source=source_tag,
                                hotel_name=target.get("hotel_name", ""),
                                city=target.get("city", ""),
                                rating_raw=rating_raw,
                                rating_scale=scale,
                                title=title,
                                text=text,
                                language="tr",
                                published_date=pub_date,
                                author=author,
                                hotel_url=url,
                            )
                            if self.filter_record(rec, turkish_only):
                                collected.append(rec)
            finally:
                browser.close()

        return collected[:max_reviews]
