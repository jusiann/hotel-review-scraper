"""Team collaboration, cross-student hotel/review collision guard, and team merger.

Designed for 4+ students sharing one Git repository:
- Each student writes ONLY to `team_data/contributors/<student_name>/<source>.csv`
  (prevents Git merge conflicts between contributors).
- `team_data/shared_registry/scraped_hotels.json` tracks every hotel ID/URL/name already
  scraped by any teammate so nobody wastes free API credits on the same hotel twice.
- `team_data/shared_registry/seen_hashes.txt` tracks every review `content_hash` already
  collected across the entire team for real-time deduplication.
- `team-merge` combines all contributors into a single deduplicated professor-format CSV
  (`YorumID,Yorum,Yorumtarihi,Rating`).
"""

from __future__ import annotations

import csv
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from src.config import CONFIG_DIR, PROJECT_ROOT
from src.models import CSV_COLUMNS, ReviewRecord, clean_text, utc_now_iso
from src.storage import EXPORT_COLUMNS, _row_to_record, append_reviews_to_source_csv, load_csv_rows

TEAM_DATA_DIR = PROJECT_ROOT / "team_data"
CONTRIBUTORS_DIR = TEAM_DATA_DIR / "contributors"
SHARED_REGISTRY_DIR = TEAM_DATA_DIR / "shared_registry"
TEAM_MERGED_DIR = TEAM_DATA_DIR / "merged"
TEAM_EXPORT_DIR = TEAM_DATA_DIR / "export"
SCRAPED_HOTELS_FILE = SHARED_REGISTRY_DIR / "scraped_hotels.json"
SEEN_HASHES_FILE = SHARED_REGISTRY_DIR / "seen_hashes.txt"
TEAM_ASSIGNMENTS_FILE = CONFIG_DIR / "team_assignments.json"

_SLUG_RE = re.compile(r"[^a-z0-9_-]+")
_NORM_NAME_RE = re.compile(r"[^\w]+", re.UNICODE)


def sanitize_contributor_name(name: str) -> str:
    """Normalize a student/contributor name into a safe folder slug."""
    tr_map = str.maketrans("çğıİöşüÇĞÖŞÜ ", "cgiiosucgosu_")
    cleaned = clean_text(name).translate(tr_map).lower()
    slug = _SLUG_RE.sub("_", cleaned).strip("_")
    return slug or "anonymous"


def normalize_hotel_key(hotel_name: str, city: str = "") -> str:
    norm_name = _NORM_NAME_RE.sub("", clean_text(hotel_name).lower())
    norm_city = _NORM_NAME_RE.sub("", clean_text(city).lower())
    if not norm_name:
        return ""
    return f"{norm_name}|{norm_city}" if norm_city else norm_name


def normalize_maps_url(url: str) -> str:
    """Extract stable Google Maps place identity (e.g. hex fid '!1s0x...:0x...') when present."""
    raw = clean_text(url)
    if not raw:
        return ""
    match = re.search(r"!1s(0x[0-9a-fA-F]+:0x[0-9a-fA-F]+)", raw)
    if match:
        return f"fid:{match.group(1).lower()}"
    return raw.split("?")[0].rstrip("/").lower()


def load_team_assignments(path: Path = TEAM_ASSIGNMENTS_FILE) -> Dict[str, Any]:
    if not path.exists():
        return {"slots": {}}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {"slots": {}}
    except (OSError, json.JSONDecodeError):
        return {"slots": {}}


SLOT_ALIASES = {
    "student1": "adil",
    "student2": "metehan",
    "student3": "aysegul",
    "student4": "umut",
    "ayşegül": "aysegul",
}


def filter_hotels_config_for_slot(
    hotels_config: Dict[str, Any],
    team_slot: str,
    assignments_path: Path = TEAM_ASSIGNMENTS_FILE,
) -> Dict[str, Any]:
    """Return a copy of hotels_config restricted to cities assigned to `team_slot`."""
    raw_slot = sanitize_contributor_name(team_slot) if clean_text(team_slot) else ""
    slot_key = SLOT_ALIASES.get(raw_slot, raw_slot)
    if not slot_key or slot_key == "all":
        return hotels_config

    assignments = load_team_assignments(assignments_path)
    slot_info = (assignments.get("slots") or {}).get(slot_key)
    if not slot_info:
        return hotels_config

    allowed_cities = {c.strip().lower() for c in slot_info.get("cities", []) if c.strip()}
    if not allowed_cities:
        return hotels_config

    filtered = dict(hotels_config)
    filtered["search_queries"] = [
        q for q in hotels_config.get("search_queries", [])
        if str(q.get("city", "")).strip().lower() in allowed_cities
    ]
    filtered["hotel_names"] = [
        h for h in hotels_config.get("hotel_names", [])
        if str(h.get("city", "")).strip().lower() in allowed_cities
    ]
    filtered["tripadvisor_urls"] = [
        u for u in hotels_config.get("tripadvisor_urls", [])
        if str(u.get("city", "")).strip().lower() in allowed_cities
    ]
    return filtered


class TeamRegistry:
    """Shared anti-collision registry of already-scraped hotels and seen review hashes."""

    def __init__(
        self,
        scraped_hotels_file: Path = SCRAPED_HOTELS_FILE,
        seen_hashes_file: Path = SEEN_HASHES_FILE,
    ) -> None:
        self.scraped_hotels_file = scraped_hotels_file
        self.seen_hashes_file = seen_hashes_file
        self.hotel_ids: Set[str] = set()
        self.hotel_keys: Set[str] = set()
        self.hotel_urls: Set[str] = set()
        self.hotels_meta: Dict[str, Dict[str, Any]] = {}
        self.seen_hashes: Set[str] = set()
        self.load()

    def load(self) -> None:
        if self.scraped_hotels_file.exists():
            try:
                data = json.loads(self.scraped_hotels_file.read_text(encoding="utf-8"))
                self.hotel_ids = set(data.get("hotel_ids", []))
                self.hotel_keys = set(data.get("hotel_keys", []))
                self.hotel_urls = set(data.get("hotel_urls", []))
                self.hotels_meta = dict(data.get("hotels_meta", {}))
            except (OSError, json.JSONDecodeError):
                pass

        if self.seen_hashes_file.exists():
            try:
                self.seen_hashes = {
                    line.strip()
                    for line in self.seen_hashes_file.read_text(encoding="utf-8").splitlines()
                    if line.strip()
                }
            except OSError:
                pass

    def save(self) -> None:
        self.scraped_hotels_file.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "updated_at": utc_now_iso(),
            "total_unique_hotels": len(self.hotel_keys) or len(self.hotel_ids),
            "total_seen_reviews": len(self.seen_hashes),
            "hotel_ids": sorted(self.hotel_ids),
            "hotel_keys": sorted(self.hotel_keys),
            "hotel_urls": sorted(self.hotel_urls),
            "hotels_meta": self.hotels_meta,
        }
        self.scraped_hotels_file.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

        self.seen_hashes_file.parent.mkdir(parents=True, exist_ok=True)
        self.seen_hashes_file.write_text(
            "\n".join(sorted(self.seen_hashes)) + ("\n" if self.seen_hashes else ""),
            encoding="utf-8",
        )

    def is_review_seen(self, content_hash: str) -> bool:
        return bool(content_hash) and content_hash in self.seen_hashes

    def is_hotel_scraped(
        self,
        *,
        hotel_id: str = "",
        cid: str = "",
        fid: str = "",
        place_id: str = "",
        hotel_name: str = "",
        city: str = "",
        url: str = "",
    ) -> bool:
        for ident in (hotel_id, cid, fid, place_id):
            val = clean_text(ident)
            if val and val in self.hotel_ids:
                return True

        norm_url = normalize_maps_url(url)
        if norm_url and norm_url in self.hotel_urls:
            return True
        if norm_url.startswith("fid:") and norm_url[4:] in self.hotel_ids:
            return True

        key_with_city = normalize_hotel_key(hotel_name, city)
        key_only_name = normalize_hotel_key(hotel_name, "")
        if key_with_city and key_with_city in self.hotel_keys:
            return True
        if key_only_name and key_only_name in self.hotel_keys:
            return True
        return False

    def register_hotel(
        self,
        *,
        contributor: str = "",
        source: str = "",
        hotel_id: str = "",
        cid: str = "",
        fid: str = "",
        place_id: str = "",
        hotel_name: str = "",
        city: str = "",
        url: str = "",
        review_count: int = 0,
    ) -> None:
        for ident in (hotel_id, cid, fid, place_id):
            val = clean_text(ident)
            if val:
                self.hotel_ids.add(val)

        norm_url = normalize_maps_url(url)
        if norm_url:
            self.hotel_urls.add(norm_url)
            if norm_url.startswith("fid:"):
                self.hotel_ids.add(norm_url[4:])

        key_city = normalize_hotel_key(hotel_name, city)
        key_name = normalize_hotel_key(hotel_name, "")
        if key_city:
            self.hotel_keys.add(key_city)
        if key_name:
            self.hotel_keys.add(key_name)

        meta_key = key_city or key_name or clean_text(cid or fid or place_id or hotel_id or norm_url)
        if meta_key:
            existing = self.hotels_meta.get(meta_key, {})
            sources = sorted(set(existing.get("sources", [])) | ({source} if source else set()))
            contributors = sorted(set(existing.get("contributors", [])) | ({contributor} if contributor else set()))
            self.hotels_meta[meta_key] = {
                "hotel_name": hotel_name or existing.get("hotel_name", ""),
                "city": city or existing.get("city", ""),
                "contributors": contributors,
                "sources": sources,
                "reviews": max(int(existing.get("reviews", 0)), int(review_count)),
            }

    def register_reviews(self, records: Iterable[ReviewRecord], contributor: str = "") -> int:
        added = 0
        hotel_counts: Counter[Tuple[str, str, str, str]] = Counter()
        for rec in records:
            if rec.content_hash and rec.content_hash not in self.seen_hashes:
                self.seen_hashes.add(rec.content_hash)
                added += 1
            if rec.hotel_name:
                hotel_counts[(rec.hotel_name, rec.city, rec.source, rec.hotel_url)] += 1

        for (h_name, h_city, h_src, h_url), cnt in hotel_counts.items():
            self.register_hotel(
                contributor=contributor,
                source=h_src,
                hotel_name=h_name,
                city=h_city,
                url=h_url,
                review_count=cnt,
            )
        return added

    def rebuild_from_contributors(
        self,
        contributors_dir: Path = CONTRIBUTORS_DIR,
        serper_cache_file: Optional[Path] = None,
        encoding: str = "utf-8-sig",
        clear_existing: bool = False,
    ) -> Dict[str, int]:
        """Synchronize the shared hotel & hash registry from all contributor CSVs.

        By default this is ADDITIVE (`clear_existing=False`) so previously registered
        hotels and review hashes (e.g. from private/raw-hidden contributors) are
        never wiped when another teammate runs `team-sync`.
        """
        if clear_existing:
            self.hotel_ids.clear()
            self.hotel_keys.clear()
            self.hotel_urls.clear()
            self.hotels_meta.clear()
            self.seen_hashes.clear()

        total_rows = 0
        contributors_count = 0

        if contributors_dir.exists():
            for student_dir in sorted(p for p in contributors_dir.iterdir() if p.is_dir()):
                student = student_dir.name
                csv_files = sorted(student_dir.glob("*.csv"))
                if not csv_files:
                    continue
                contributors_count += 1
                for csv_file in csv_files:
                    rows = load_csv_rows(csv_file, encoding=encoding)
                    total_rows += len(rows)
                    records = [_row_to_record(r) for r in rows if r.get("text")]
                    self.register_reviews(records, contributor=student)

        # Also enrich with cached Serper hotel IDs (cid/fid/placeId) for completed hotels
        if serper_cache_file and serper_cache_file.exists():
            try:
                sc = json.loads(serper_cache_file.read_text(encoding="utf-8"))
                completed = set(sc.get("completed_hotels", []))
                for h in sc.get("hotels", []):
                    hid = h.get("cid") or h.get("fid") or h.get("placeId") or ""
                    if hid and hid in completed:
                        self.register_hotel(
                            contributor="adil",
                            source="serper_google_maps",
                            cid=str(h.get("cid") or ""),
                            fid=str(h.get("fid") or ""),
                            place_id=str(h.get("placeId") or ""),
                            hotel_name=str(h.get("name") or ""),
                            city=str(h.get("city") or ""),
                            url=str(h.get("url") or ""),
                        )
            except (OSError, json.JSONDecodeError):
                pass

        self.save()
        return {
            "contributors": contributors_count,
            "raw_rows_scanned": total_rows,
            "unique_hashes": len(self.seen_hashes),
            "unique_hotels": len(self.hotels_meta),
            "hotel_ids": len(self.hotel_ids),
        }


def contributor_dir_path(contributor: str, contributors_dir: Path = CONTRIBUTORS_DIR) -> Path:
    return contributors_dir / sanitize_contributor_name(contributor)


def save_contributor_reviews(
    contributor: str,
    source_name: str,
    records: Iterable[ReviewRecord],
    *,
    registry: Optional[TeamRegistry] = None,
    contributors_dir: Path = CONTRIBUTORS_DIR,
    encoding: str = "utf-8-sig",
) -> Tuple[Path, int, int, int]:
    """Save deduplicated reviews into team_data/contributors/<contributor>/<source>.csv.

    Skips any review already present in the shared team registry.
    Returns (csv_path, added_count, skipped_team_duplicates, total_in_file).
    """
    slug = sanitize_contributor_name(contributor)
    target_dir = contributor_dir_path(slug, contributors_dir)
    target_dir.mkdir(parents=True, exist_ok=True)

    fresh: List[ReviewRecord] = []
    skipped_dups = 0
    local_seen: Set[str] = set()

    for rec in records:
        if not rec.text:
            continue
        if rec.content_hash in local_seen:
            skipped_dups += 1
            continue
        if registry is not None and registry.is_review_seen(rec.content_hash):
            skipped_dups += 1
            continue
        local_seen.add(rec.content_hash)
        fresh.append(rec)

    csv_path, added, total_in_file = append_reviews_to_source_csv(
        source_name,
        fresh,
        raw_dir=target_dir,
        encoding=encoding,
    )

    if registry is not None and fresh:
        registry.register_reviews(fresh, contributor=slug)
        registry.save()

    return csv_path, added, skipped_dups, total_in_file


def export_contributor_extracted_data(
    contributor: str,
    *,
    contributors_dir: Path = CONTRIBUTORS_DIR,
    project_root: Path = PROJECT_ROOT,
    require_rating: bool = True,
    require_date: bool = True,
    encoding: str = "utf-8-sig",
) -> Tuple[Path, int]:
    """Export a contributor's own clean deduplicated delivery CSV into `<name>-extracted-data/`.

    Produces `<project_root>/<slug>-extracted-data/all_reviews_deduplicated.csv`
    with exact columns: YorumID,Yorum,Yorumtarihi,Rating.
    """
    slug = sanitize_contributor_name(contributor)
    src_dir = contributor_dir_path(slug, contributors_dir)
    out_dir = project_root / f"{slug}-extracted-data"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "all_reviews_deduplicated.csv"

    by_hash: Dict[str, ReviewRecord] = {}
    if src_dir.exists():
        for csv_file in sorted(src_dir.glob("*.csv")):
            for row in load_csv_rows(csv_file, encoding=encoding):
                rec = _row_to_record(row)
                if not rec.text:
                    continue
                prev = by_hash.get(rec.content_hash)
                if prev is None or rec.richness_score() > prev.richness_score():
                    by_hash[rec.content_hash] = rec

    records = sorted(
        by_hash.values(),
        key=lambda r: (r.source, r.city, r.hotel_name, r.published_date),
    )

    exported = 0
    with out_path.open("w", encoding=encoding, newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=EXPORT_COLUMNS)
        writer.writeheader()
        for rec in records:
            if not rec.text:
                continue
            if require_rating and rec.rating is None:
                continue
            if require_date and not rec.published_date:
                continue
            exported += 1
            rating_out = ""
            if rec.rating is not None:
                rating_out = int(rec.rating) if rec.rating.is_integer() else rec.rating
            writer.writerow(
                {
                    "YorumID": exported,
                    "Yorum": rec.text,
                    "Yorumtarihi": rec.published_date,
                    "Rating": rating_out,
                }
            )
    return out_path, exported


def merge_team_datasets(
    *,
    contributors_dir: Path = CONTRIBUTORS_DIR,
    project_root: Path = PROJECT_ROOT,
    merged_dir: Path = TEAM_MERGED_DIR,
    export_dir: Path = TEAM_EXPORT_DIR,
    delivery_filename: str = "team_otel_yorumlari.csv",
    require_rating: bool = True,
    require_date: bool = True,
    encoding: str = "utf-8-sig",
) -> Tuple[Path, Path, Dict[str, Any]]:
    """Merge ALL contributors' CSVs (plus any `<name>-extracted-data/` exports) into one deduplicated dataset."""
    merged_dir.mkdir(parents=True, exist_ok=True)
    export_dir.mkdir(parents=True, exist_ok=True)

    by_hash: Dict[str, Tuple[str, ReviewRecord]] = {}
    per_contributor_raw: Counter[str] = Counter()
    per_contributor_unique: Counter[str] = Counter()
    per_source_unique: Counter[str] = Counter()
    by_rating: Counter[int] = Counter()
    raw_total = 0
    seen_contributors_from_raw: Set[str] = set()

    if contributors_dir.exists():
        for student_dir in sorted(p for p in contributors_dir.iterdir() if p.is_dir()):
            student = student_dir.name
            csv_files = sorted(student_dir.glob("*.csv"))
            if not csv_files:
                continue
            seen_contributors_from_raw.add(student)
            for csv_file in csv_files:
                rows = load_csv_rows(csv_file, encoding=encoding)
                per_contributor_raw[student] += len(rows)
                raw_total += len(rows)
                for row in rows:
                    rec = _row_to_record(row)
                    if not rec.text:
                        continue
                    prev = by_hash.get(rec.content_hash)
                    if prev is None or rec.richness_score() > prev[1].richness_score():
                        by_hash[rec.content_hash] = (student, rec)

    # Also include any `<name>-extracted-data/all_reviews_deduplicated.csv` whose raw folder is private/absent
    if project_root.exists():
        for ext_dir in sorted(project_root.glob("*-extracted-data")):
            if not ext_dir.is_dir():
                continue
            student = sanitize_contributor_name(ext_dir.name.replace("-extracted-data", ""))
            if student in seen_contributors_from_raw:
                continue
            delivery_csv = ext_dir / "all_reviews_deduplicated.csv"
            if not delivery_csv.exists():
                continue
            rows = load_csv_rows(delivery_csv, encoding=encoding)
            per_contributor_raw[student] += len(rows)
            raw_total += len(rows)
            for row in rows:
                text = row.get("Yorum") or row.get("text") or ""
                if not text:
                    continue
                rec = ReviewRecord(
                    source=f"{student}_extracted",
                    hotel_name=row.get("hotel_name", ""),
                    city=row.get("city", ""),
                    rating=row.get("Rating") or row.get("rating"),
                    text=text,
                    published_date=row.get("Yorumtarihi") or row.get("published_date") or "",
                )
                prev = by_hash.get(rec.content_hash)
                if prev is None or rec.richness_score() > prev[1].richness_score():
                    by_hash[rec.content_hash] = (student, rec)

    merged_items = sorted(
        by_hash.values(),
        key=lambda pair: (pair[0], pair[1].source, pair[1].city, pair[1].hotel_name, pair[1].published_date),
    )

    merged_path = merged_dir / "team_all_reviews.csv"
    merged_cols = ["contributor"] + CSV_COLUMNS
    with merged_path.open("w", encoding=encoding, newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=merged_cols)
        writer.writeheader()
        for student, rec in merged_items:
            row = rec.to_csv_row()
            row["contributor"] = student
            writer.writerow(row)
            per_contributor_unique[student] += 1
            per_source_unique[rec.source] += 1
            if rec.rating is not None:
                by_rating[int(round(rec.rating))] += 1

    delivery_path = export_dir / delivery_filename
    exported = 0
    with delivery_path.open("w", encoding=encoding, newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=EXPORT_COLUMNS)
        writer.writeheader()
        for _, rec in merged_items:
            if not rec.text:
                continue
            if require_rating and rec.rating is None:
                continue
            if require_date and not rec.published_date:
                continue
            exported += 1
            rating_out = ""
            if rec.rating is not None:
                rating_out = int(rec.rating) if rec.rating.is_integer() else rec.rating
            writer.writerow(
                {
                    "YorumID": exported,
                    "Yorum": rec.text,
                    "Yorumtarihi": rec.published_date,
                    "Rating": rating_out,
                }
            )

    stats = {
        "raw_total_before_dedup": raw_total,
        "total_unique_reviews": len(merged_items),
        "duplicates_removed": max(0, raw_total - len(merged_items)),
        "exported_delivery_rows": exported,
        "by_contributor_raw": dict(per_contributor_raw.most_common()),
        "by_contributor_unique": dict(per_contributor_unique.most_common()),
        "by_source": dict(per_source_unique.most_common()),
        "by_rating": {str(k): by_rating.get(k, 0) for k in range(1, 6)},
    }
    return merged_path, delivery_path, stats
