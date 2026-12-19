"""Unit tests for schema normalization, quota guard, CSV storage/export, and all collectors."""

from __future__ import annotations

import csv
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict

from src.collectors.apify_collector import ApifyGoogleMapsCollector, ApifyTripAdvisorCollector
from src.collectors.google_places_collector import GooglePlacesCollector
from src.collectors.hasdata_collector import HasDataCollector
from src.collectors.hf_gmaps_hotels_collector import HuggingFaceTurkishGmapsHotelsCollector
from src.collectors.local_json_collector import LocalJsonCollector
from src.collectors.outscraper_collector import OutscraperCollector
from src.collectors.searchapi_collector import SearchApiCollector
from src.collectors.serpapi_collector import SerpApiCollector
from src.collectors.serper_collector import SerperCollector
from src.collectors.tripadvisor_api_collector import TripAdvisorApiCollector
from src.config import Settings
from src.models import ReviewRecord, is_likely_turkish, normalize_rating
from src.quota import QuotaExceededError, QuotaTracker
from src.storage import (
    EXPORT_COLUMNS,
    append_reviews_to_source_csv,
    export_delivery_csv,
    merge_all_sources,
)
from src.team import (
    TeamRegistry,
    export_contributor_extracted_data,
    filter_hotels_config_for_slot,
    merge_team_datasets,
    save_contributor_reviews,
)


def _dummy_settings() -> Settings:
    return Settings(
        serpapi_api_key="test-serp",
        serper_api_key="test-serper",
        searchapi_api_key="test-searchapi",
        hasdata_api_key="test-hasdata",
        outscraper_api_key="test-out",
        apify_api_token="test-apify",
        tripadvisor_api_key="test-ta",
        google_places_api_key="test-gp",
        serpapi_monthly_limit=5,
        serper_monthly_limit=20,
        searchapi_monthly_limit=5,
        hasdata_monthly_limit=5,
        outscraper_monthly_limit=10,
        apify_tripadvisor_monthly_limit=20,
        apify_gmaps_monthly_limit=20,
        tripadvisor_monthly_limit=50,
        google_places_monthly_limit=50,
        contributor_name="adil",
        team_slot="student2",
        request_timeout=10,
        min_delay_seconds=0.0,
        max_delay_seconds=0.0,
        csv_encoding="utf-8-sig",
        turkish_only_default=True,
        playwright_headless=True,
    )


class TestModelsAndNormalization(unittest.TestCase):
    def test_normalize_rating_scales(self) -> None:
        self.assertEqual(normalize_rating(5, 5.0), (5.0, 5.0, 5.0))
        self.assertEqual(normalize_rating("4,5 yıldız", 5.0), (4.5, 4.5, 5.0))
        self.assertEqual(normalize_rating(80, 100.0), (4.0, 80.0, 100.0))
        self.assertEqual(normalize_rating(90, 5.0), (4.5, 90.0, 100.0))

    def test_turkish_detection(self) -> None:
        self.assertTrue(is_likely_turkish("Otel çok temizdi, kahvaltı harikaydı ve personel güler yüzlüydü.", "tr"))
        self.assertTrue(is_likely_turkish("Odalar cok temiz ama yemekler biraz soguktu.", ""))
        self.assertFalse(is_likely_turkish("Great hotel near the beach, amazing breakfast and friendly staff!", "tr"))
        self.assertFalse(is_likely_turkish("Superb ....", "tr"))
        self.assertFalse(is_likely_turkish("جدا رائعه", "tr"))
        self.assertFalse(is_likely_turkish("Love it. Beatiful view. And food specially börek.", "tr"))
        self.assertFalse(is_likely_turkish("Отличный отель, очень чисто и вкусно.", "ru"))


class TestQuotaTracker(unittest.TestCase):
    def test_monthly_limit_enforced(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            qfile = Path(tmp) / "quota.json"
            qt = QuotaTracker(limits={"serpapi": 3}, state_file=qfile)
            self.assertEqual(qt.remaining("serpapi"), 3)
            qt.consume("serpapi", 2)
            self.assertEqual(qt.used("serpapi"), 2)
            self.assertEqual(qt.remaining("serpapi"), 1)
            qt.consume("serpapi", 1)
            self.assertFalse(qt.can_consume("serpapi", 1))
            with self.assertRaises(QuotaExceededError):
                qt.consume("serpapi", 1)

            # Reload from disk
            qt2 = QuotaTracker(limits={"serpapi": 3}, state_file=qfile)
            self.assertEqual(qt2.used("serpapi"), 3)


class TestStorageAndDeliveryExport(unittest.TestCase):
    def test_independent_csv_merge_dedup_and_delivery_export(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            raw_dir = Path(tmp) / "raw"
            merged_dir = Path(tmp) / "merged"
            export_dir = Path(tmp) / "export"

            r1 = ReviewRecord(
                source="serpapi_google_maps",
                hotel_name="Rixos Downtown Antalya",
                city="Antalya",
                rating=5,
                text="Harika bir otel, deniz manzarası ve kahvaltı mükemmeldi.",
                published_date="2026-08-15",
            )
            # Duplicate of r1 from another provider with missing date (lower richness)
            r1_dup = ReviewRecord(
                source="outscraper_google_maps",
                hotel_name="Rixos Downtown Antalya",
                city="",
                rating=5,
                text="Harika bir otel, deniz manzarası ve kahvaltı mükemmeldi.",
                published_date="",
            )
            r2 = ReviewRecord(
                source="outscraper_google_maps",
                hotel_name="Divan Istanbul",
                city="İstanbul",
                rating=2,
                text="Oda temizliği yetersizdi ve klima çalışmıyordu, tavsiye etmem.",
                published_date="2026-09-02",
            )

            _, added1, total1 = append_reviews_to_source_csv("serpapi_google_maps", [r1, r1], raw_dir=raw_dir)
            self.assertEqual(added1, 1)
            self.assertEqual(total1, 1)

            _, added2, total2 = append_reviews_to_source_csv("outscraper_google_maps", [r1_dup, r2], raw_dir=raw_dir)
            self.assertEqual(added2, 2)
            self.assertEqual(total2, 2)

            merged_path, stats = merge_all_sources(raw_dir=raw_dir, merged_dir=merged_dir)
            self.assertTrue(merged_path.exists())
            self.assertEqual(stats["raw_total_before_dedup"], 3)
            self.assertEqual(stats["duplicates_removed"], 1)
            self.assertEqual(stats["total_reviews"], 2)

            export_path, exported = export_delivery_csv(
                merged_dir=merged_dir,
                export_dir=export_dir,
                require_rating=True,
                require_date=True,
            )
            self.assertEqual(exported, 2)
            with export_path.open("r", encoding="utf-8-sig", newline="") as fh:
                reader = csv.DictReader(fh)
                self.assertEqual(reader.fieldnames, EXPORT_COLUMNS)
                rows = list(reader)
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0]["YorumID"], "1")
            self.assertEqual(rows[1]["YorumID"], "2")
            # Richer duplicate (with published_date) was preserved
            dates = {r["Yorumtarihi"] for r in rows}
            self.assertEqual(dates, {"2026-08-15", "2026-09-02"})
            ratings = {r["Rating"] for r in rows}
            self.assertEqual(ratings, {"5", "2"})

            # Playwright CSV stays separate from default merge unless explicitly included
            pw_rec = ReviewRecord(
                source="playwright_gmaps",
                hotel_name="Rixos Kemer",
                city="Antalya",
                rating=4,
                text="Havuzu ve plajı harikaydı, ailece çok memnun kaldık.",
                published_date="2026-10-01",
            )
            append_reviews_to_source_csv("playwright_gmaps", [pw_rec], raw_dir=raw_dir)
            _, stats_default = merge_all_sources(raw_dir=raw_dir, merged_dir=merged_dir)
            self.assertEqual(stats_default["total_reviews"], 2)
            _, stats_with_pw = merge_all_sources(raw_dir=raw_dir, merged_dir=merged_dir, exclude_sources=set())
            self.assertEqual(stats_with_pw["total_reviews"], 3)


class TestCollectorParsers(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.settings = _dummy_settings()
        self.quota = QuotaTracker(self.settings.quota_limits(), state_file=Path(self.tmp.name) / "q.json")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_serpapi_parser(self) -> None:
        col = SerpApiCollector(self.settings, self.quota)
        payload: Dict[str, Any] = {
            "place_info": {"title": "Titanic Lara"},
            "reviews": [
                {
                    "review_id": "abc1",
                    "rating": 5,
                    "iso_date": "2026-07-10T10:00:00Z",
                    "extracted_snippet": {"original": "Otel çok güzel, yemekler ve havuz harikaydı."},
                    "user": {"name": "Mehmet K."},
                },
                {
                    "review_id": "abc2",
                    "rating": 4,
                    "iso_date": "2026-07-09T10:00:00Z",
                    "extracted_snippet": {"original": "Nice resort with great pools and service."},
                    "user": {"name": "John D."},
                },
            ],
        }
        recs = col.parse_reviews_response(payload, "Titanic Lara", "Antalya", "https://maps.google.com", turkish_only=True)
        self.assertEqual(len(recs), 1)
        self.assertEqual(recs[0].rating, 5.0)
        self.assertEqual(recs[0].published_date, "2026-07-10T10:00:00Z")

    def test_outscraper_parser(self) -> None:
        col = OutscraperCollector(self.settings, self.quota)
        payload = {
            "data": [
                {
                    "name": "Delphin Imperial",
                    "city": "Antalya",
                    "reviews_data": [
                        {
                            "review_id": "o1",
                            "review_text": "Personel çok ilgiliydi, odalar tertemizdi.",
                            "review_rating": 5,
                            "review_datetime_utc": "08/12/2026 14:20:00",
                            "review_language": "tr",
                            "author_title": "Ayşe T.",
                        }
                    ],
                }
            ]
        }
        recs = col.parse_response(payload, default_city="Antalya", turkish_only=True)
        self.assertEqual(len(recs), 1)
        self.assertEqual(recs[0].hotel_name, "Delphin Imperial")
        self.assertEqual(recs[0].rating, 5.0)

    def test_apify_tripadvisor_and_gmaps_parsers(self) -> None:
        ta_col = ApifyTripAdvisorCollector(self.settings, self.quota)
        ta_items = [
            {
                "id": "991",
                "rating": 3,
                "title": "Ortalama bir tatil",
                "text": "Konum güzel ama yemekler çeşit olarak zayıf kaldı.",
                "lang": "tr",
                "publishedDate": "2026-06-20",
                "placeInfo": {"name": "Voyage Bodrum", "webUrl": "https://ta.example/1"},
                "user": {"username": "gezgintr"},
            }
        ]
        ta_recs = ta_col.parse_items(ta_items, {"https://ta.example/1": {"city": "Muğla"}}, turkish_only=True)
        self.assertEqual(len(ta_recs), 1)
        self.assertEqual(ta_recs[0].city, "Muğla")
        self.assertEqual(ta_recs[0].rating, 3.0)

        gm_col = ApifyGoogleMapsCollector(self.settings, self.quota)
        gm_items = [
            {
                "reviewId": "gm1",
                "title": "NG Sapanca",
                "city": "Sakarya",
                "stars": 4,
                "text": "Doğa içinde huzurlu bir otel, kahvaltısı gayet başarılı.",
                "originalLanguage": "tr",
                "publishedAtDate": "2026-05-11T09:00:00Z",
            }
        ]
        gm_recs = gm_col.parse_items(gm_items, {}, turkish_only=True)
        self.assertEqual(len(gm_recs), 1)
        self.assertEqual(gm_recs[0].rating, 4.0)

    def test_tripadvisor_api_parser(self) -> None:
        col = TripAdvisorApiCollector(self.settings, self.quota)
        payload = {
            "data": [
                {
                    "id": "555",
                    "lang": "tr",
                    "rating": 1,
                    "title": "Hayal kırıklığı",
                    "text": "Oda çok pisti, resepsiyon hiç ilgilenmedi. Bir daha gelmem.",
                    "published_date": "2026-04-01T12:00:00Z",
                    "user": {"username": "ali_k"},
                }
            ]
        }
        recs = col.parse_reviews_response(payload, "Örnek Otel", "İzmir", turkish_only=True)
        self.assertEqual(len(recs), 1)
        self.assertEqual(recs[0].rating, 1.0)
        self.assertEqual(recs[0].published_date, "2026-04-01T12:00:00Z")

    def test_google_places_parser(self) -> None:
        col = GooglePlacesCollector(self.settings, self.quota)
        payload = {
            "places": [
                {
                    "displayName": {"text": "Museum Hotel Kapadokya"},
                    "googleMapsUri": "https://maps.google.com/?cid=1",
                    "reviews": [
                        {
                            "name": "places/1/reviews/rev99",
                            "rating": 5,
                            "publishTime": "2026-09-18T11:30:00Z",
                            "originalText": {"text": "Manzara ve hizmet olağanüstüydü, kesinlikle tavsiye ederim.", "languageCode": "tr"},
                            "authorAttribution": {"displayName": "Zeynep A."},
                        }
                    ],
                }
            ]
        }
        recs = col.parse_response(payload, default_city="Nevşehir", turkish_only=True)
        self.assertEqual(len(recs), 1)
        self.assertEqual(recs[0].rating, 5.0)
        self.assertEqual(recs[0].city, "Nevşehir")

    def test_local_json_parser(self) -> None:
        col = LocalJsonCollector(self.settings, self.quota)
        target = {
            "source_tag": "otelpuan_ornek",
            "hotel_name": "Kemer Resort",
            "city": "Antalya",
            "rating_scale": 100,
            "items_path": "data.reviews",
            "fields": {
                "id": "id",
                "text": "comment",
                "rating": "score",
                "date": "createdAt",
                "author": "user.name",
            },
        }
        payload = {
            "data": {
                "reviews": [
                    {
                        "id": 42,
                        "comment": "Ailece çok memnun kaldık, havuz ve yemekler harikaydı.",
                        "score": 90,
                        "createdAt": "2026-08-01",
                        "user": {"name": "Caner"},
                    }
                ]
            }
        }
        recs = col.parse_page_items(payload, target, turkish_only=True)
        self.assertEqual(len(recs), 1)
        self.assertEqual(recs[0].rating, 4.5)
        self.assertEqual(recs[0].rating_raw, 90.0)
        self.assertEqual(recs[0].rating_scale, 100.0)

    def test_hf_gmaps_hotels_parser(self) -> None:
        col = HuggingFaceTurkishGmapsHotelsCollector(self.settings, self.quota)
        self.assertTrue(col.is_configured())
        payload = {
            "rows": [
                {
                    "row_idx": 101,
                    "row": {
                        "place_name": "Lara Resort Hotel",
                        "place_category": "Otel",
                        "place_category_types": ["hotel"],
                        "review_rating": 5,
                        "review_text": "Otel çok güzel, denizi ve yemekleri harikaydı.",
                        "review_date": "2 hafta önce",
                    },
                },
                {
                    "row_idx": 102,
                    "row": {
                        "place_name": "Meşhur Kebapçı",
                        "place_category": "Restoran",
                        "place_category_types": ["restaurant"],
                        "review_rating": 5,
                        "review_text": "Kebaplar çok lezzetliydi, tavsiye ederim.",
                        "review_date": "1 ay önce",
                    },
                },
            ]
        }
        recs = col.parse_rows(payload, turkish_only=True)
        self.assertEqual(len(recs), 1)
        self.assertEqual(recs[0].hotel_name, "Lara Resort Hotel")
        self.assertEqual(recs[0].rating, 5.0)
        self.assertEqual(recs[0].published_date, "2025-07-10")

    def test_serper_searchapi_hasdata_parsers(self) -> None:
        serper = SerperCollector(self.settings, self.quota)
        s_recs = serper.parse_reviews_response(
            {
                "reviews": [
                    {
                        "id": "sp1",
                        "rating": 4,
                        "isoDate": "2026-06-15",
                        "snippet": "Odamız temizdi ve kahvaltısı gayet yeterliydi.",
                        "user": {"name": "Emre"},
                    }
                ]
            },
            "Grand Otel",
            "Ankara",
            "https://example.com",
            turkish_only=True,
        )
        self.assertEqual(len(s_recs), 1)
        self.assertEqual(s_recs[0].rating, 4.0)

        searchapi = SearchApiCollector(self.settings, self.quota)
        sa_recs = searchapi.parse_reviews_response(
            {
                "reviews": [
                    {
                        "review_id": "sa1",
                        "rating": 2,
                        "iso_date": "2026-03-11",
                        "original_snippet": "Fiyat performans olarak beklentimizi hiç karşılamadı.",
                        "user": {"name": "Selin"},
                    }
                ]
            },
            "Butik Otel",
            "İzmir",
            "",
            turkish_only=True,
        )
        self.assertEqual(len(sa_recs), 1)
        self.assertEqual(sa_recs[0].rating, 2.0)

        hasdata = HasDataCollector(self.settings, self.quota)
        hd_recs = hasdata.parse_reviews_response(
            {
                "reviews": [
                    {
                        "reviewId": "hd1",
                        "rating": 5,
                        "isoDate": "2026-08-22",
                        "extractedSnippet": {"original": "Tatilimiz muhteşem geçti, personel güler yüzlüydü."},
                        "user": {"name": "Deniz"},
                    }
                ]
            },
            "Bodrum Resort",
            "Muğla",
            "",
            turkish_only=True,
        )
        self.assertEqual(len(hd_recs), 1)
        self.assertEqual(hd_recs[0].rating, 5.0)


class TestTeamCollisionAndMerge(unittest.TestCase):
    def test_team_registry_skips_hotels_and_deduplicates_across_students(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            contrib_dir = root / "contributors"
            reg = TeamRegistry(
                scraped_hotels_file=root / "scraped_hotels.json",
                seen_hashes_file=root / "seen_hashes.txt",
            )

            r_adil_1 = ReviewRecord(
                source="serper_google_maps",
                hotel_name="May Thermal Resort",
                city="Afyonkarahisar",
                rating=5,
                text="Harika bir termal otel, personel çok ilgiliydi.",
                published_date="2026-10-01",
            )
            reg.register_hotel(
                contributor="adil",
                source="serper_google_maps",
                cid="123456789",
                hotel_name="May Thermal Resort",
                city="Afyonkarahisar",
            )
            _, added_a, skipped_a, _ = save_contributor_reviews(
                "adil",
                "serper_google_maps",
                [r_adil_1],
                registry=reg,
                contributors_dir=contrib_dir,
            )
            self.assertEqual(added_a, 1)
            self.assertEqual(skipped_a, 0)

            # Reload registry as Teammate 2
            reg2 = TeamRegistry(
                scraped_hotels_file=root / "scraped_hotels.json",
                seen_hashes_file=root / "seen_hashes.txt",
            )
            self.assertTrue(reg2.is_hotel_scraped(cid="123456789"))
            self.assertTrue(reg2.is_hotel_scraped(hotel_name="May Thermal Resort", city="Afyonkarahisar"))
            self.assertFalse(reg2.is_hotel_scraped(hotel_name="Çeşme Yeni Otel", city="İzmir"))

            # Teammate 2 tries to save one duplicate review + one fresh review
            r_dup = ReviewRecord(
                source="serper_google_maps",
                hotel_name="May Thermal Resort",
                city="Afyonkarahisar",
                rating=5,
                text="Harika bir termal otel, personel çok ilgiliydi.",
                published_date="2026-10-01",
            )
            r_new = ReviewRecord(
                source="serper_google_maps",
                hotel_name="Çeşme Yeni Otel",
                city="İzmir",
                rating=4,
                text="Denizi ve kahvaltısı gayet güzeldi, tekrar geliriz.",
                published_date="2026-11-05",
            )
            _, added_b, skipped_b, _ = save_contributor_reviews(
                "ayse",
                "serper_google_maps",
                [r_dup, r_new],
                registry=reg2,
                contributors_dir=contrib_dir,
            )
            self.assertEqual(added_b, 1)
            self.assertEqual(skipped_b, 1)

            # Personal `<name>-extracted-data/all_reviews_deduplicated.csv` export
            ext_p, ext_cnt = export_contributor_extracted_data(
                "ayse",
                contributors_dir=contrib_dir,
                project_root=root,
                require_rating=True,
                require_date=True,
            )
            self.assertEqual(ext_p, root / "ayse-extracted-data" / "all_reviews_deduplicated.csv")
            self.assertEqual(ext_cnt, 1)

            # Team merge combines both contributors cleanly with zero duplicates
            merged_p, delivery_p, stats = merge_team_datasets(
                contributors_dir=contrib_dir,
                project_root=root,
                merged_dir=root / "merged",
                export_dir=root / "export",
                require_rating=True,
                require_date=True,
            )
            self.assertTrue(merged_p.exists())
            self.assertTrue(delivery_p.exists())
            self.assertEqual(stats["total_unique_reviews"], 2)
            self.assertEqual(stats["duplicates_removed"], 0)
            self.assertEqual(stats["by_contributor_unique"], {"adil": 1, "ayse": 1})

    def test_slot_filtering(self) -> None:
        cfg = {
            "search_queries": [
                {"city": "Antalya", "query": "Antalya Lara otel"},
                {"city": "İzmir", "query": "Çeşme otel"},
                {"city": "Bursa", "query": "Uludağ otel"},
            ],
            "hotel_names": [
                {"city": "Antalya", "name": "Rixos"},
                {"city": "İzmir", "name": "Ilıca"},
            ],
            "tripadvisor_urls": [],
        }
        s2 = filter_hotels_config_for_slot(cfg, "metehan")
        self.assertEqual([q["city"] for q in s2["search_queries"]], ["İzmir"])
        self.assertEqual([h["city"] for h in s2["hotel_names"]], ["İzmir"])

        # Backwards-compatible alias & Turkish spelling
        s3 = filter_hotels_config_for_slot(cfg, "ayşegül")
        self.assertEqual([q["city"] for q in s3["search_queries"]], ["Antalya"])
        s3_alias = filter_hotels_config_for_slot(cfg, "student3")
        self.assertEqual([q["city"] for q in s3_alias["search_queries"]], ["Antalya"])


if __name__ == "__main__":
    unittest.main()
