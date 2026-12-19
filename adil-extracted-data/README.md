# adil-extracted-data

Google Maps Türkiye otel yorumlarından derlenmiş, tekilleştirilmiş veri seti.

## Dosya Bilgisi

- **Dosya:** [`all_reviews_deduplicated.csv`](all_reviews_deduplicated.csv)
- **Satır sayısı:** 41.792 (tekrarsız)
- **Dosya boyutu:** 15.48 MB
- **Kodlama:** UTF-8 (`utf-8-sig`)
- **Şema:** `YorumID,Yorum,Yorumtarihi,Rating`
- **Tarih aralığı:** `2011-03-04` – `2026-12-19`
- **Benzersiz tesis sayısı:** 1.547

## Kaynak Dağılımı

| Toplayıcı | Asıl Kaynak | Tekil Yorum | Kapsam |
|---|---|---:|---|
| Serper.dev API | Google Maps Türkiye (2011–2026) | 31.569 | Bursa, Sakarya, Afyonkarahisar, Yalova, Bolu (100 otel) |
| Playwright (Chromium) | Google Maps Türkiye (2012–2026) | 7.128 | 17 il, 1.440 otel (Antalya, Muğla, İstanbul, İzmir, Balıkesir, Çanakkale, Aydın, Nevşehir vb.) |
| Hugging Face (`opdullah/turkish-google-maps-reviews`) | Google Maps Türkiye (2017–2025) | 3.095 | Otel/konaklama kategorisi filtresi |
| **Toplam** | **Google Maps Türkiye** | **41.792** | **1.547 tesis** |

## Puan Dağılımı (1–5)

| Puan | Adet |
|---|---:|
| 1 | 4.831 |
| 2 | 1.484 |
| 3 | 2.169 |
| 4 | 3.926 |
| 5 | 29.382 |

Ham kaynak dosyaları yerel ortamda (`data/raw/`) saklanmaktadır. Ekip içi çakışma kontrolü `team_data/shared_registry/` altındaki otel kimlikleri ve SHA-256 hash listesi üzerinden yürütülür.
