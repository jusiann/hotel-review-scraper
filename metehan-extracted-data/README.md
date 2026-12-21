# metehan-extracted-data

Metehan tarafından Serper.dev API üzerinden Google Maps Türkiye otel sayfalarından toplanıp tekilleştirilmiş Türkçe otel yorumları veri seti.

## Dosya Bilgisi

- **Dosya:** [`all_reviews_deduplicated.csv`](all_reviews_deduplicated.csv)
- **Satır sayısı:** 29.732 (tekrarsız, ekip genelinde 0 çakışma)
- **Dosya boyutu:** 10.85 MB
- **Kodlama:** UTF-8 (`utf-8-sig`)
- **Şema:** `YorumID,Yorum,Yorumtarihi,Rating`
- **Tarih aralığı:** `2013-07-09` – `2026-12-20`
- **Benzersiz tesis sayısı:** 125
- **Ortalama yorum uzunluğu:** 333.6 karakter

## İl Dağılımı

| İl | Yorum Sayısı |
|---|---:|
| Muğla | 7.749 |
| Balıkesir | 5.961 |
| İzmir | 5.315 |
| Denizli | 4.528 |
| Aydın | 3.230 |
| Kütahya | 2.949 |
| **Toplam** | **29.732** |

## Puan Dağılımı (1–5)

| Puan | Adet |
|---|---:|
| 1 | 2.928 |
| 2 | 828 |
| 3 | 1.378 |
| 4 | 2.502 |
| 5 | 22.096 |

Ham kaynak dosyası [`../team_data/contributors/metehan/serper_google_maps.csv`](../team_data/contributors/metehan/serper_google_maps.csv) konumundadır.
