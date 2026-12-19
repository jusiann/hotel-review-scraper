# Adil — Extracted Turkish Hotel Reviews Dataset (`adil-extracted-data`)

Clean, deduplicated, zero-overlap Turkish hotel reviews collected by **Adil** from **Google Maps Turkey** (`2011–2026`).

## Dataset File

- **[`all_reviews_deduplicated.csv`](all_reviews_deduplicated.csv)** — **41,792 unique Turkish hotel reviews** (`15.48 MB`, UTF-8 `utf-8-sig`)
- **Columns:** `YorumID,Yorum,Yorumtarihi,Rating`
- **Date Range:** `2011-03-04` → `2026-12-19`
- **Unique Hotels:** **1,547** across Turkey
- **Duplicates:** `0` (verified via SHA-256 `content_hash`)

## Source Breakdown (Merged into `all_reviews_deduplicated.csv`)

| Collection Method | Original Source | Unique Reviews | Coverage |
|---|---|---:|---|
| Serper.dev API | Google Maps Turkey *(2011–2026)* | **31,569** | 5 cities, 100 hotels (Bursa, Sakarya/Sapanca, Afyonkarahisar, Yalova, Bolu) |
| Playwright (Chromium) | Google Maps Turkey *(2012–2026)* | **7,128** | 17 cities, 1,440 hotels (Antalya, Muğla, İstanbul, İzmir, Balıkesir, Çanakkale, Aydın, Nevşehir…) |
| Hugging Face (`opdullah/turkish-google-maps-reviews`) | Google Maps Turkey *(2017–2025)* | **3,095** | Turkey-wide hotel category filter |
| **Total (Deduplicated)** | **Google Maps Turkey** | **41,792** | **1,547 unique hotels** |

## Rating Distribution (`1–5`)

- **1★:** 4,831
- **2★:** 1,484
- **3★:** 2,169
- **4★:** 3,926
- **5★:** 29,382

*(Raw source CSVs remain locally outside Git in `data/raw/`, while `team_data/shared_registry/` holds deduplication hashes and scraped hotel IDs so teammates never duplicate work.)*
