"""Turkish Hotel Review Multi-Source Team Collector App & CLI.

Supports both:
- Interactive app mode: run `python main.py` (or `python main.py menu`)
- Direct CLI commands: `status`, `run`, `team-status`, `team-sync`, `team-merge`, `merge`, `export`, `stats`

Team Anti-Collision Architecture (4+ students sharing one Git repository):
- Each student writes independently to `team_data/contributors/<name>/<source>.csv` (no Git conflicts).
- `team_data/shared_registry/scraped_hotels.json` and `seen_hashes.txt` ensure teammates
  never spend free API credits on hotels or reviews already collected by another teammate.
- `config/team_assignments.json` assigns non-overlapping Turkish city groups per student slot.
- Final professor delivery CSV format: `YorumID,Yorum,Yorumtarihi,Rating`.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Any, Dict, List

from src.collectors import COLLECTOR_REGISTRY
from src.config import (
    CACHE_DIR,
    DEFAULT_HOTELS_CONFIG,
    EXPORT_DIR,
    MERGED_DIR,
    PROJECT_ROOT,
    RAW_DIR,
    Settings,
    ensure_data_dirs,
)
from src.quota import QuotaTracker, current_month_key
from src.storage import (
    PLAYWRIGHT_SOURCES,
    append_reviews_to_source_csv,
    export_delivery_csv,
    load_csv_rows,
    load_master_stats,
    merge_all_sources,
    source_csv_path,
)
from src.team import (
    CONTRIBUTORS_DIR,
    TEAM_EXPORT_DIR,
    TEAM_MERGED_DIR,
    TeamRegistry,
    export_contributor_extracted_data,
    filter_hotels_config_for_slot,
    load_team_assignments,
    merge_team_datasets,
    sanitize_contributor_name,
    save_contributor_reviews,
)


def setup_logging(verbose: bool = False) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)-7s | %(message)s",
        datefmt="%H:%M:%S",
        force=True,
    )


def load_hotels_config(path: Path) -> Dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"Otel yapılandırma dosyası bulunamadı: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def upsert_env_vars(updates: Dict[str, str], env_path: Path | None = None) -> Path:
    """Create or update key=value pairs in .env while preserving existing comments and keys."""
    path = env_path or (PROJECT_ROOT / ".env")
    if not path.exists():
        example = PROJECT_ROOT / ".env.example"
        lines = example.read_text(encoding="utf-8").splitlines() if example.exists() else []
    else:
        lines = path.read_text(encoding="utf-8").splitlines()

    remaining = dict(updates)
    new_lines: List[str] = []
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            key = stripped.split("=", 1)[0].strip()
            if key in remaining:
                new_lines.append(f"{key}={remaining.pop(key)}")
                continue
        new_lines.append(line)

    for key, val in remaining.items():
        new_lines.append(f"{key}={val}")

    path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
    return path


def cmd_status(settings: Settings, quota: QuotaTracker) -> int:
    ensure_data_dirs()
    registry = TeamRegistry()
    month = current_month_key()
    print(f"\n=== Türkçe Otel Yorum Toplayıcı Durumu (Ay: {month}) ===")
    print(f"Aktif Öğrenci : {settings.contributor_name or '(tanımlanmamış)'}")
    print(f"Atanan Slot   : {settings.team_slot or 'all (tüm şehirler)'}")
    print(f"Ekip Kayıt    : {len(registry.hotels_meta)} otel | {len(registry.seen_hashes)} tekil yorum hash'i\n")

    header = f"{'Kaynak':<20} {'Hazır':<7} {'Aylık Kota':<18} {'Yerel CSV':<10} {'Ücretsiz Plan'}"
    print(header)
    print("-" * len(header) + "-" * 25)

    for key, cls in COLLECTOR_REGISTRY.items():
        collector = cls(settings=settings, quota=quota, team_registry=registry)
        ready = "EVET" if collector.is_configured() else "HAYIR"
        if collector.quota_key:
            used = quota.used(collector.quota_key)
            lim = quota.limit(collector.quota_key)
            quota_str = f"{used}/{lim} {collector.quota_unit}"
        else:
            quota_str = "Limitsiz (yerel)"

        csv_file = source_csv_path(collector.name, RAW_DIR)
        raw_count = len(load_csv_rows(csv_file, encoding=settings.csv_encoding)) if csv_file.exists() else 0
        print(f"{key:<20} {ready:<7} {quota_str:<18} {raw_count:<10} {collector.free_tier_info}")

    master_stats = load_master_stats(merged_dir=MERGED_DIR, encoding=settings.csv_encoding)
    print(f"\nYerel birleştirilmiş (data/merged/all_reviews.csv): {master_stats['total_reviews']}")
    print("İpucu: Menü için 'python main.py', ekip durumu için 'python main.py team-status' yazın.\n")
    return 0


def cmd_team_status(settings: Settings) -> int:
    registry = TeamRegistry()
    assignments = load_team_assignments()
    print("\n=== Ekip İşbirliği & Çakışma Koruma Durumu ===\n")
    print(f"Ortak kayıtlı otel sayısı (atlanacak) : {len(registry.hotels_meta)}")
    print(f"Ortak kayıtlı yorum hash'i (tekil)    : {len(registry.seen_hashes)}")

    print("\nKatkı Yapan Öğrenciler (team_data/contributors/):")
    if CONTRIBUTORS_DIR.exists():
        student_dirs = sorted(p for p in CONTRIBUTORS_DIR.iterdir() if p.is_dir())
        if not student_dirs:
            print("  (Henüz katkı yok)")
        for sdir in student_dirs:
            total = 0
            parts = []
            for cf in sorted(sdir.glob("*.csv")):
                cnt = len(load_csv_rows(cf, encoding=settings.csv_encoding))
                total += cnt
                parts.append(f"{cf.stem}:{cnt}")
            print(f"  - {sdir.name:<16}: {total:>7} yorum  ({', '.join(parts)})")
    else:
        print("  (Henüz team_data/contributors klasörü yok)")

    print("\nŞehir/Bölge Slot Paylaşımı (config/team_assignments.json):")
    for slot_key, info in (assignments.get("slots") or {}).items():
        cities = ", ".join(info.get("cities", [])[:8])
        more = f" (+{len(info.get('cities', [])) - 8})" if len(info.get("cities", [])) > 8 else ""
        print(f"  - {slot_key:<10} | {info.get('label', '')}: {cities}{more}")
    print()
    return 0


def cmd_team_sync(settings: Settings) -> int:
    registry = TeamRegistry()
    serper_cache = CACHE_DIR / "serper_hotels.json"
    summary = registry.rebuild_from_contributors(
        contributors_dir=CONTRIBUTORS_DIR,
        serper_cache_file=serper_cache if serper_cache.exists() else None,
        encoding=settings.csv_encoding,
    )
    print("\n=== Ekip Çakışma Kayıt Defteri Güncellendi ===")
    print(f"Katkı yapan öğrenci : {summary['contributors']}")
    print(f"Taranan ham satır   : {summary['raw_rows_scanned']}")
    print(f"Tekil yorum hash'i  : {summary['unique_hashes']}")
    print(f"Kayıtlı otel sayısı : {summary['unique_hotels']} (ID: {summary['hotel_ids']})")
    print("Artık 'git add team_data/ && git commit && git push' ile ekiple paylaşabilirsiniz.\n")
    return 0


def cmd_team_merge(args: argparse.Namespace, settings: Settings) -> int:
    merged_path, delivery_path, stats = merge_team_datasets(
        contributors_dir=CONTRIBUTORS_DIR,
        merged_dir=TEAM_MERGED_DIR,
        export_dir=TEAM_EXPORT_DIR,
        delivery_filename=args.filename,
        require_rating=not args.allow_unrated,
        require_date=args.require_date,
        encoding=settings.csv_encoding,
    )
    print("\n=== Ekip Verileri Birleştirildi & Tekilleştirildi ===")
    print(f"Ham toplam satır    : {stats['raw_total_before_dedup']}")
    print(f"Silinen çakışma     : {stats['duplicates_removed']}")
    print(f"Tekil toplam yorum  : {stats['total_unique_reviews']}")
    print(f"Teslim CSV satırı   : {stats['exported_delivery_rows']}")
    print(f"Detaylı CSV         : {merged_path}")
    print(f"Teslim CSV          : {delivery_path}  (YorumID,Yorum,Yorumtarihi,Rating)")

    print("\nÖğrenci Bazlı Tekil Katkı:")
    for student, cnt in stats["by_contributor_unique"].items():
        raw_c = stats["by_contributor_raw"].get(student, cnt)
        print(f"  - {student:<16}: {cnt:>7} tekil (ham: {raw_c})")

    print("\nPuan Dağılımı (1-5):")
    for star, cnt in stats["by_rating"].items():
        print(f"  {star} yıldız : {cnt}")
    print()
    return 0


def cmd_run(args: argparse.Namespace, settings: Settings, quota: QuotaTracker) -> int:
    ensure_data_dirs()
    hotels_cfg = load_hotels_config(Path(args.config))
    turkish_only = not args.all_languages

    contributor = sanitize_contributor_name(args.contributor or settings.contributor_name or "")
    team_slot = (args.team_slot or settings.team_slot or "").strip()
    use_team_guard = not args.no_team_guard
    registry = TeamRegistry() if use_team_guard else None

    if team_slot:
        hotels_cfg = filter_hotels_config_for_slot(hotels_cfg, team_slot)
        logging.info(
            "Ekip slot filtresi aktif: '%s' (%d arama sorgusu, %d otel)",
            team_slot,
            len(hotels_cfg.get("search_queries", [])),
            len(hotels_cfg.get("hotel_names", [])),
        )

    if args.source == "all":
        selected_keys = [k for k in COLLECTOR_REGISTRY.keys() if k not in PLAYWRIGHT_SOURCES]
    else:
        selected_keys = [s.strip() for s in args.source.split(",") if s.strip()]
        unknown = [k for k in selected_keys if k not in COLLECTOR_REGISTRY]
        if unknown:
            print(f"Bilinmeyen kaynak(lar): {', '.join(unknown)}")
            print(f"Geçerli kaynaklar: {', '.join(COLLECTOR_REGISTRY.keys())}")
            return 2

    total_new = 0
    ran_any = False
    ran_playwright = False
    ran_non_playwright = False

    for key in selected_keys:
        cls = COLLECTOR_REGISTRY[key]
        collector = cls(
            settings=settings,
            quota=quota,
            team_registry=registry,
            contributor=contributor,
        )
        if not collector.is_configured():
            logging.info("[%s] Yapılandırılmamış (API anahtarı veya hedef eksik), atlanıyor.", key)
            continue

        ran_any = True
        if key in PLAYWRIGHT_SOURCES:
            ran_playwright = True
        else:
            ran_non_playwright = True

        logging.info("=== Başlatılıyor: %s (%s) ===", key, collector.description)
        try:
            collect_kwargs: Dict[str, Any] = {
                "max_reviews": args.max_reviews,
                "turkish_only": turkish_only,
            }
            if key == "playwright_gmaps" and getattr(args, "playwright_profile", ""):
                collect_kwargs["user_data_dir"] = args.playwright_profile
            records = collector.collect(hotels_cfg, **collect_kwargs)
        except Exception as exc:
            logging.error("[%s] Beklenmeyen hata: %s", key, exc)
            continue

        csv_path, added, total_in_file = append_reviews_to_source_csv(
            collector.name,
            records,
            raw_dir=RAW_DIR,
            encoding=settings.csv_encoding,
        )
        total_new += added
        logging.info(
            "[%s] Yerel kayıt -> %s (+%d yeni, dosyada toplam %d yorum)",
            key,
            csv_path,
            added,
            total_in_file,
        )

        # Also save directly into the student's isolated team contributor folder + `<name>-extracted-data/`
        if contributor and contributor != "anonymous":
            c_path, c_added, c_skipped, c_total = save_contributor_reviews(
                contributor,
                collector.name,
                records,
                registry=registry,
                contributors_dir=CONTRIBUTORS_DIR,
                encoding=settings.csv_encoding,
            )
            logging.info(
                "[%s] Ekip katkısı (%s) -> %s (+%d yeni, %d ekip çakışması engellendi, toplam %d)",
                key,
                contributor,
                c_path,
                c_added,
                c_skipped,
                c_total,
            )
            ext_path, ext_count = export_contributor_extracted_data(
                contributor,
                contributors_dir=CONTRIBUTORS_DIR,
                project_root=PROJECT_ROOT,
                require_rating=True,
                require_date=args.require_date,
                encoding=settings.csv_encoding,
            )
            print(f"Kişisel temiz CSV ({contributor}) -> {ext_path} ({ext_count} tekil yorum)")

    if not ran_any:
        print("\nHiçbir kaynak çalışmadı. Önce '.env' içine en az bir ücretsiz API anahtarı ekleyin")
        print("veya Playwright kurun. Durumu görmek için: python main.py status\n")
        return 1

    print(f"\nToplam yeni eklenen yorum (ham kaynaklar): {total_new}")

    if ran_playwright and not args.no_export:
        pw_raw = source_csv_path("playwright_gmaps", RAW_DIR)
        if pw_raw.exists():
            pw_export, pw_count = export_delivery_csv(
                source_path=pw_raw,
                export_dir=EXPORT_DIR,
                filename="playwright_otel_yorumlari.csv",
                require_rating=True,
                require_date=args.require_date,
                encoding=settings.csv_encoding,
            )
            print(f"Playwright AYRI teslim CSV -> {pw_export} ({pw_count} yorum)")

    if ran_non_playwright and not args.no_merge:
        exclude = set() if args.include_playwright else set(PLAYWRIGHT_SOURCES)
        merged_path, stats = merge_all_sources(
            raw_dir=RAW_DIR,
            merged_dir=MERGED_DIR,
            encoding=settings.csv_encoding,
            exclude_sources=exclude,
        )
        print(
            f"Birleştirildi (API/Açık Kaynaklar) -> {merged_path} "
            f"(Tekil: {stats['total_reviews']}, Silinen tekrar: {stats['duplicates_removed']})"
        )

    if ran_non_playwright and not args.no_export:
        export_path, exported = export_delivery_csv(
            merged_dir=MERGED_DIR,
            export_dir=EXPORT_DIR,
            require_rating=True,
            require_date=args.require_date,
            encoding=settings.csv_encoding,
        )
        print(f"API Teslim formatı (YorumID,Yorum,Yorumtarihi,Rating) -> {export_path} ({exported} yorum)")

    return 0


def cmd_merge(args: argparse.Namespace, settings: Settings) -> int:
    ensure_data_dirs()
    exclude = set() if args.include_playwright else set(PLAYWRIGHT_SOURCES)
    merged_path, stats = merge_all_sources(
        raw_dir=RAW_DIR,
        merged_dir=MERGED_DIR,
        encoding=settings.csv_encoding,
        exclude_sources=exclude,
    )
    print(f"\nBirleştirme tamamlandı -> {merged_path}")
    print(f"Ham toplam       : {stats['raw_total_before_dedup']}")
    print(f"Silinen tekrar   : {stats['duplicates_removed']}")
    print(f"Tekil yorum      : {stats['total_reviews']}")
    print(f"Puanlı yorum     : {stats['rated_reviews']}")

    if not args.no_export:
        export_path, exported = export_delivery_csv(
            merged_dir=MERGED_DIR,
            export_dir=EXPORT_DIR,
            require_rating=True,
            require_date=args.require_date,
            encoding=settings.csv_encoding,
        )
        print(f"Teslim CSV       : {export_path} ({exported} yorum)\n")
    return 0


def cmd_export(args: argparse.Namespace, settings: Settings) -> int:
    ensure_data_dirs()
    if args.merge_first:
        merge_all_sources(raw_dir=RAW_DIR, merged_dir=MERGED_DIR, encoding=settings.csv_encoding)

    export_path, exported = export_delivery_csv(
        merged_dir=MERGED_DIR,
        export_dir=EXPORT_DIR,
        filename=args.filename,
        require_rating=not args.allow_unrated,
        require_date=args.require_date,
        encoding=settings.csv_encoding,
    )
    print(f"\nDışa aktarıldı (YorumID,Yorum,Yorumtarihi,Rating) -> {export_path}")
    print(f"Toplam satır: {exported}\n")
    return 0


def cmd_stats(settings: Settings) -> int:
    ensure_data_dirs()
    stats = load_master_stats(merged_dir=MERGED_DIR, encoding=settings.csv_encoding)
    print("\n=== Veri Seti İstatistikleri (data/merged/all_reviews.csv) ===")
    print(f"Toplam tekil yorum  : {stats['total_reviews']}")
    print(f"Puanlı yorum        : {stats['rated_reviews']}")
    print(f"Ortalama uzunluk    : {stats['avg_text_length']} karakter")

    print("\nPuan Dağılımı (1-5):")
    for star, count in stats["by_rating"].items():
        print(f"  {star} yıldız : {count}")

    print("\nKaynak Dağılımı:")
    for src, count in stats["by_source"].items():
        print(f"  {src:<24}: {count}")

    print("\nÖne Çıkan Şehirler:")
    for city, count in stats["top_cities"].items():
        print(f"  {city:<24}: {count}")
    print()
    return 0


def _interactive_setup_profile() -> None:
    print("\n--- Öğrenci Profili & Ücretsiz API Anahtarı Ayarları ---")
    assignments = load_team_assignments()
    slots = assignments.get("slots") or {}
    print("\nEkip Üyeleri & Eşit Bölge Slotları:")
    for k, info in slots.items():
        if k == "adil":
            continue
        print(f"  {k:<10} -> {info.get('label', '')}")

    name = input("\nAdınız (metehan / aysegul / umut): ").strip()
    slug = sanitize_contributor_name(name) if name else ""
    if slug == "adil":
        print("UYARI: 'adil' klasörü tamamlanmıştır. Lütfen kendi adınızı girin (metehan / aysegul / umut).")
        return
    default_slot = slug if slug in slots else ""
    slot_prompt = f"Şehir slotu (varsayılan: {default_slot or 'tümü'}): "
    slot = input(slot_prompt).strip() or default_slot

    updates: Dict[str, str] = {}
    if slug:
        updates["CONTRIBUTOR_NAME"] = slug
    if slot:
        updates["TEAM_SLOT"] = slot

    print("\nKullanmak istediğiniz ücretsiz API anahtarlarını girin (geçmek için Enter):")
    api_prompts = [
        ("SERPER_API_KEY", "Serper.dev (2.500 ücretsiz kredi - https://serper.dev/)"),
        ("SERPAPI_API_KEY", "SerpApi (250/ay - https://serpapi.com/)"),
        ("HASDATA_API_KEY", "HasData (1.000 kredi/ay - https://app.hasdata.com/)"),
        ("OUTSCRAPER_API_KEY", "Outscraper (500 yorum/ay - https://app.outscraper.com/)"),
        ("APIFY_API_TOKEN", "Apify ($5/ay - https://console.apify.com/)"),
        ("SEARCHAPI_API_KEY", "SearchApi.io (100 arama - https://www.searchapi.io/)"),
        ("TRIPADVISOR_API_KEY", "TripAdvisor Content API (5.000/ay)"),
    ]
    for env_key, label in api_prompts:
        val = input(f"  {label}: ").strip()
        if val:
            updates[env_key] = val

    if updates:
        env_file = upsert_env_vars(updates)
        print(f"\nAyarlar kaydedildi -> {env_file} (Git'te gizlidir, paylaşılmaz)\n")
    else:
        print("\nDeğişiklik yapılmadı.\n")


def cmd_menu() -> int:
    """Friendly interactive terminal menu for all 4 team members."""
    while True:
        settings = Settings.load()
        quota = QuotaTracker(limits=settings.quota_limits())
        registry = TeamRegistry()

        print("\n============================================================")
        print("   TÜRKÇE OTEL YORUM TOPLAYICI — EKİP UYGULAMASI (v2.0)")
        print("============================================================")
        print(f"  Öğrenci      : {settings.contributor_name or '(henüz ayarlanmadı)'}")
        print(f"  Şehir Slotu  : {settings.team_slot or 'tüm şehirler'}")
        print(f"  Ekip Havuzu  : {len(registry.seen_hashes)} tekil yorum | {len(registry.hotels_meta)} kayıtlı otel")
        print("------------------------------------------------------------")
        print("  1) Öğrenci Profili & API Anahtarlarını Ayarla (.env)")
        print("  2) Yorum Toplamayı Başlat (Ekip Çakışma Korumalı)")
        print("  3) API Durumu & Ücretsiz Kotaları Göster")
        print("  4) Ekip İstatistiklerini Göster (Kim Ne Kadar Çekti?)")
        print("  5) Tüm Ekip Verilerini Birleştir -> Teslim CSV Üret")
        print("  6) Çakışma Kayıt Defterini Güncelle (Git Push Öncesi)")
        print("  0) Çıkış")
        print("------------------------------------------------------------")

        choice = input("Seçiminiz [0-6]: ").strip()
        if choice == "0":
            print("Görüşmek üzere!")
            return 0
        if choice == "1":
            _interactive_setup_profile()
        elif choice == "2":
            if not settings.contributor_name:
                print("\nÖnce 1. seçenekten adınızı (ve şehir slotunuzu) ayarlayın!")
                continue
            print(f"\nKullanılabilir kaynaklar: {', '.join(COLLECTOR_REGISTRY.keys())}")
            src = input("Kaynak (varsayılan: serper veya 'all'): ").strip() or "serper"
            max_r_str = input("Maksimum yorum hedefi (varsayılan: 40000): ").strip() or "40000"
            try:
                max_r = int(max_r_str)
            except ValueError:
                max_r = 40000
            run_args = argparse.Namespace(
                source=src,
                max_reviews=max_r,
                config=str(DEFAULT_HOTELS_CONFIG),
                all_languages=False,
                no_merge=False,
                no_export=False,
                require_date=True,
                include_playwright=False,
                playwright_profile="",
                contributor=settings.contributor_name,
                team_slot=settings.team_slot,
                no_team_guard=False,
            )
            cmd_run(run_args, settings, quota)
        elif choice == "3":
            cmd_status(settings, quota)
        elif choice == "4":
            cmd_team_status(settings)
        elif choice == "5":
            tm_args = argparse.Namespace(
                filename="team_otel_yorumlari.csv",
                allow_unrated=False,
                require_date=True,
            )
            cmd_team_merge(tm_args, settings)
        elif choice == "6":
            cmd_team_sync(settings)
        else:
            print("Geçersiz seçim, lütfen 0-6 arası bir rakam girin.")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="hotel-reviewer",
        description="Çok kaynaklı & Ekip Çakışma Korumalı Türkçe Otel Yorumu Toplayıcı (CSV)",
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="Detaylı log çıktısı")
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("menu", help="Etkileşimli uygulama menüsünü aç")
    sub.add_parser("status", help="API anahtarlarını, aylık ücretsiz kotaları ve CSV sayılarını göster")
    sub.add_parser("team-status", help="Ekip katkılarını, kayıtlı otel sayısını ve şehir slotlarını göster")
    sub.add_parser("team-sync", help="team_data/contributors altından çakışma kayıt defterini yenile")

    p_tm = sub.add_parser("team-merge", help="Tüm öğrencilerin verilerini tekilleştirip teslim CSV üret")
    p_tm.add_argument("--filename", default="team_otel_yorumlari.csv", help="Çıktı teslim CSV adı")
    p_tm.add_argument("--allow-unrated", action="store_true", help="Puansız yorumları da dahil et")
    p_tm.add_argument("--require-date", action="store_true", default=True, help="Sadece tarihi dolu yorumlar")

    p_run = sub.add_parser("run", help="Seçilen kaynak(lar)dan çakışma korumalı yorum topla")
    p_run.add_argument(
        "--source",
        default="all",
        help=f"Kaynak adı, virgülle ayrılmış liste veya 'all'. Seçenekler: {', '.join(COLLECTOR_REGISTRY.keys())}",
    )
    p_run.add_argument(
        "--max-reviews",
        type=int,
        default=200,
        help="Kaynak başına bu çalıştırmada çekilecek maksimum yorum sayısı (varsayılan: 200)",
    )
    p_run.add_argument(
        "--config",
        default=str(DEFAULT_HOTELS_CONFIG),
        help="Otel/arama listesi JSON dosyası (varsayılan: config/hotels.json)",
    )
    p_run.add_argument("--contributor", default="", help="Öğrenci/katılımcı adı (adil, metehan, aysegul, umut)")
    p_run.add_argument("--team-slot", default="", help="Atanan şehir slotu (metehan, aysegul, umut)")
    p_run.add_argument("--no-team-guard", action="store_true", help="Ortak ekip çakışma filtresini devre dışı bırak")
    p_run.add_argument("--all-languages", action="store_true", help="Türkçe filtresini kapat")
    p_run.add_argument("--no-merge", action="store_true", help="Çalışma sonrası yerel birleştirmeyi atla")
    p_run.add_argument("--no-export", action="store_true", help="Teslim CSV dışa aktarımını atla")
    p_run.add_argument("--require-date", action="store_true", help="Teslim CSV'de tarihi boş satırları atla")
    p_run.add_argument("--include-playwright", action="store_true", help="Birleştirmeye Playwright CSV'sini de dahil et")
    p_run.add_argument(
        "--playwright-profile",
        default="",
        help="Playwright için kalıcı tarayıcı profili klasörü",
    )

    p_merge = sub.add_parser("merge", help="data/raw/*.csv dosyalarını tekilleştirip birleştir")
    p_merge.add_argument("--no-export", action="store_true", help="Teslim CSV dışa aktarımını atla")
    p_merge.add_argument("--require-date", action="store_true", help="Teslim CSV'de tarihi boş satırları atla")
    p_merge.add_argument("--include-playwright", action="store_true", help="Birleştirmeye Playwright CSV'sini de dahil et")

    p_export = sub.add_parser("export", help="YorumID,Yorum,Yorumtarihi,Rating formatında CSV üret")
    p_export.add_argument("--filename", default="otel_yorumlari.csv", help="Çıktı dosya adı")
    p_export.add_argument("--merge-first", action="store_true", help="Dışa aktarmadan önce raw CSV'leri birleştir")
    p_export.add_argument("--allow-unrated", action="store_true", help="Puansız yorumları da dahil et")
    p_export.add_argument("--require-date", action="store_true", help="Sadece tarihi dolu yorumları dahil et")

    sub.add_parser("stats", help="Birleştirilmiş veri seti istatistiklerini göster")
    return parser


def main(argv: List[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass

    parser = build_parser()
    args = parser.parse_args(argv)
    setup_logging(verbose=args.verbose)

    if not args.command or args.command == "menu":
        return cmd_menu()

    settings = Settings.load()
    quota = QuotaTracker(limits=settings.quota_limits())

    if args.command == "status":
        return cmd_status(settings, quota)
    if args.command == "team-status":
        return cmd_team_status(settings)
    if args.command == "team-sync":
        return cmd_team_sync(settings)
    if args.command == "team-merge":
        return cmd_team_merge(args, settings)
    if args.command == "run":
        return cmd_run(args, settings, quota)
    if args.command == "merge":
        return cmd_merge(args, settings)
    if args.command == "export":
        return cmd_export(args, settings)
    if args.command == "stats":
        return cmd_stats(settings)
    return 0


if __name__ == "__main__":
    sys.exit(main())
