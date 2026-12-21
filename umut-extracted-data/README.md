# umut-extracted-data

Umut tarafından Serper.dev API üzerinden Google Maps Türkiye otel sayfalarından toplanıp tekilleştirilmiş Türkçe otel yorumları veri seti.

> **Kapsam kısmidir.** Ücretsiz Serper kredisi (2.450) Ankara, Eskişehir, Konya ve Kocaeli'nde, Gaziantep'te ise yalnızca ilk otelde tükenmiştir. İstanbul, Nevşehir, Trabzon, Kayseri, Rize, Ordu, Samsun, Bartın, Erzurum, Kars, Şanlıurfa, Mardin, Van ve Gaziantep'in kalanı henüz taranmamıştır.

## Dosya Bilgisi

- **Dosya:** [`all_reviews_deduplicated.csv`](all_reviews_deduplicated.csv)
- **Satır sayısı:** 30.136 (tekrarsız, ekip genelinde 0 çakışma)
- **Dosya boyutu:** 8.21 MB
- **Kodlama:** UTF-8 (`utf-8-sig`)
- **Şema:** `YorumID,Yorum,Yorumtarihi,Rating`
- **Tarih aralığı:** `2013-02-28` – `2026-12-21`
- **Benzersiz tesis sayısı:** 93
- **Ortalama yorum uzunluğu:** 244.0 karakter

## İl Dağılımı

| İl | Yorum Sayısı |
|---|---:|
| Ankara | 11.273 |
| Eskişehir | 7.941 |
| Konya | 6.624 |
| Kocaeli | 4.251 |
| Gaziantep | 47 |
| **Toplam** | **30.136** |

## Puan Dağılımı (1–5)

| Puan | Adet |
|---|---:|
| 1 | 3.242 |
| 2 | 934 |
| 3 | 1.405 |
| 4 | 2.795 |
| 5 | 21.760 |

Ham kaynak dosyası [`../team_data/contributors/umut/serper_google_maps.csv`](../team_data/contributors/umut/serper_google_maps.csv) konumundadır.
