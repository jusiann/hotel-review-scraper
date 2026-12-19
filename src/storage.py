"""Independent per-source CSV storage and cross-source deduplicated master CSV merger."""

from __future__ import annotations

import csv
from collections import Counter
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set, Tuple

from src.config import EXPORT_DIR, MERGED_DIR, RAW_DIR
from src.models import CSV_COLUMNS, ReviewRecord

EXPORT_COLUMNS = ["YorumID", "Yorum", "Yorumtarihi", "Rating"]
PLAYWRIGHT_SOURCES: Set[str] = {"playwright_gmaps", "playwright_css"}


def source_csv_path(source_name: str, raw_dir: Path = RAW_DIR) -> Path:
    return raw_dir / f"{source_name}.csv"


def master_csv_path(merged_dir: Path = MERGED_DIR) -> Path:
    return merged_dir / "all_reviews.csv"


def export_csv_path(export_dir: Path = EXPORT_DIR, filename: str = "otel_yorumlari.csv") -> Path:
    return export_dir / filename


def load_csv_rows(path: Path, encoding: str = "utf-8-sig") -> List[Dict[str, str]]:
    if not path.exists():
        return []
    with path.open("r", encoding=encoding, newline="") as fh:
        reader = csv.DictReader(fh)
        return list(reader)


def _row_to_record(row: Dict[str, str]) -> ReviewRecord:
    rating_val = row.get("rating", "")
    rating_raw_val = row.get("rating_raw", "")
    scale_val = row.get("rating_scale", "5.0")
    try:
        scale_float = float(scale_val) if scale_val else 5.0
    except ValueError:
        scale_float = 5.0

    return ReviewRecord(
        source=row.get("source", ""),
        hotel_name=row.get("hotel_name", ""),
        city=row.get("city", ""),
        rating=float(rating_val) if rating_val not in ("", None) else None,
        rating_raw=float(rating_raw_val) if rating_raw_val not in ("", None) else None,
        rating_scale=scale_float,
        title=row.get("title", ""),
        text=row.get("text", ""),
        language=row.get("language", "tr"),
        published_date=row.get("published_date", ""),
        author=row.get("author", ""),
        hotel_url=row.get("hotel_url", ""),
        review_id=row.get("review_id", ""),
        content_hash=row.get("content_hash", ""),
        collected_at=row.get("collected_at", ""),
    )


def append_reviews_to_source_csv(
    source_name: str,
    records: Iterable[ReviewRecord],
    *,
    raw_dir: Path = RAW_DIR,
    encoding: str = "utf-8-sig",
) -> Tuple[Path, int, int]:
    """Append deduplicated records to data/raw/<source_name>.csv.

    Returns (csv_path, added_count, total_count_in_file).
    """
    raw_dir.mkdir(parents=True, exist_ok=True)
    path = source_csv_path(source_name, raw_dir)

    existing_rows = load_csv_rows(path, encoding=encoding)
    seen_ids = {r.get("review_id", "") for r in existing_rows if r.get("review_id")}
    seen_hashes = {r.get("content_hash", "") for r in existing_rows if r.get("content_hash")}

    new_rows: List[Dict[str, object]] = []
    for rec in records:
        if not rec.text:
            continue
        if rec.review_id in seen_ids or rec.content_hash in seen_hashes:
            continue
        seen_ids.add(rec.review_id)
        seen_hashes.add(rec.content_hash)
        new_rows.append(rec.to_csv_row())

    file_exists = path.exists() and path.stat().st_size > 0
    if new_rows or not file_exists:
        mode = "a" if file_exists else "w"
        with path.open(mode, encoding=encoding, newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=CSV_COLUMNS)
            if not file_exists:
                writer.writeheader()
            writer.writerows(new_rows)

    return path, len(new_rows), len(existing_rows) + len(new_rows)


def merge_all_sources(
    *,
    raw_dir: Path = RAW_DIR,
    merged_dir: Path = MERGED_DIR,
    encoding: str = "utf-8-sig",
    exclude_sources: Optional[Set[str]] = None,
) -> Tuple[Path, Dict[str, object]]:
    """Merge independent CSVs in data/raw/ into data/merged/all_reviews.csv.

    Deduplicates cross-source reviews by content_hash while keeping the record
    with the richest metadata (rating, date, city, title).
    """
    merged_dir.mkdir(parents=True, exist_ok=True)
    out_path = master_csv_path(merged_dir)
    excluded = set(exclude_sources) if exclude_sources is not None else set(PLAYWRIGHT_SOURCES)

    by_hash: Dict[str, ReviewRecord] = {}
    raw_total = 0
    per_file_counts: Dict[str, int] = {}

    if raw_dir.exists():
        for csv_file in sorted(raw_dir.glob("*.csv")):
            if csv_file.stem in excluded:
                continue
            rows = load_csv_rows(csv_file, encoding=encoding)
            per_file_counts[csv_file.stem] = len(rows)
            raw_total += len(rows)
            for row in rows:
                rec = _row_to_record(row)
                if not rec.text:
                    continue
                existing = by_hash.get(rec.content_hash)
                if existing is None or rec.richness_score() > existing.richness_score():
                    by_hash[rec.content_hash] = rec

    merged_records = sorted(
        by_hash.values(),
        key=lambda r: (r.source, r.city, r.hotel_name, r.published_date),
    )

    with out_path.open("w", encoding=encoding, newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for rec in merged_records:
            writer.writerow(rec.to_csv_row())

    stats = compute_stats(merged_records)
    stats["raw_total_before_dedup"] = raw_total
    stats["duplicates_removed"] = max(0, raw_total - len(merged_records))
    stats["raw_files"] = per_file_counts
    return out_path, stats


def compute_stats(records: List[ReviewRecord]) -> Dict[str, object]:
    """Compute summary statistics over a list of ReviewRecord objects."""
    by_source = Counter(r.source for r in records)
    by_city = Counter(r.city or "Bilinmiyor" for r in records)
    by_rating = Counter()
    rated_count = 0
    total_chars = 0

    for rec in records:
        total_chars += len(rec.text)
        if rec.rating is not None:
            rated_count += 1
            bucket = int(round(rec.rating))
            by_rating[bucket] += 1

    return {
        "total_reviews": len(records),
        "rated_reviews": rated_count,
        "avg_text_length": round(total_chars / len(records), 1) if records else 0.0,
        "by_source": dict(by_source.most_common()),
        "by_rating": {str(k): by_rating.get(k, 0) for k in range(1, 6)},
        "top_cities": dict(by_city.most_common(15)),
    }


def load_master_stats(
    *,
    merged_dir: Path = MERGED_DIR,
    encoding: str = "utf-8-sig",
) -> Dict[str, object]:
    path = master_csv_path(merged_dir)
    rows = load_csv_rows(path, encoding=encoding)
    records = [_row_to_record(r) for r in rows]
    return compute_stats(records)


def export_delivery_csv(
    *,
    merged_dir: Path = MERGED_DIR,
    export_dir: Path = EXPORT_DIR,
    filename: str = "otel_yorumlari.csv",
    source_path: Optional[Path] = None,
    require_rating: bool = True,
    require_date: bool = False,
    encoding: str = "utf-8-sig",
) -> Tuple[Path, int]:
    """Export deduplicated reviews in the exact requested delivery schema:

    YorumID,Yorum,Yorumtarihi,Rating
    """
    export_dir.mkdir(parents=True, exist_ok=True)
    src_path = source_path or master_csv_path(merged_dir)
    out_path = export_csv_path(export_dir, filename)

    rows = load_csv_rows(src_path, encoding=encoding)
    records = [_row_to_record(r) for r in rows]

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
