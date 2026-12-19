# adil-extracted-data

Adil tarafından toplanan tekilleştirilmiş Türkçe otel yorumları ve ek akademik referans veri seti.

## 1. Ana Veri Seti: `all_reviews_deduplicated.csv`

Google Maps Türkiye otel sayfalarından toplanıp tekilleştirilmiş, tarih ve 1–5 puan bilgisi içeren ana veri seti.

- **Dosya:** [`all_reviews_deduplicated.csv`](all_reviews_deduplicated.csv)
- **Satır sayısı:** 41.792 (tekrarsız)
- **Dosya boyutu:** 15.48 MB
- **Kodlama:** UTF-8 (`utf-8-sig`)
- **Şema:** `YorumID,Yorum,Yorumtarihi,Rating`
- **Tarih aralığı:** `2011-03-04` – `2026-12-19`
- **Benzersiz tesis sayısı:** 1.547

### Kaynak Dağılımı

| Toplayıcı | Asıl Kaynak | Tekil Yorum | Kapsam |
|---|---|---:|---|
| Serper.dev API | Google Maps Türkiye (2011–2026) | 31.569 | Bursa, Sakarya, Afyonkarahisar, Yalova, Bolu (100 otel) |
| Playwright (Chromium) | Google Maps Türkiye (2012–2026) | 7.128 | 17 il, 1.440 otel (Antalya, Muğla, İstanbul, İzmir, Balıkesir, Çanakkale, Aydın, Nevşehir vb.) |
| Hugging Face (`opdullah/turkish-google-maps-reviews`) | Google Maps Türkiye (2017–2025) | 3.095 | Otel/konaklama kategorisi filtresi |
| **Toplam** | **Google Maps Türkiye** | **41.792** | **1.547 tesis** |

### Puan Dağılımı (1–5)

| Puan | Adet |
|---|---:|
| 1 | 4.831 |
| 2 | 1.484 |
| 3 | 2.169 |
| 4 | 3.926 |
| 5 | 29.382 |

Ham kaynak dosyaları yerel ortamda (`data/raw/`) saklanmaktadır. Ekip içi çakışma kontrolü `team_data/shared_registry/` altındaki otel kimlikleri ve SHA-256 hash listesi üzerinden yürütülür.

---

## 2. Ek Akademik Veri Seti: `HUMIRSentimentDatasets.csv`

Hacettepe Üniversitesi Bilgisayar Mühendisliği Bölümü Multimedya Bilgi Erişimi Laboratuvarı (HUMIR) tarafından oluşturulan *Turkish Sentiment Analysis Dataset (TSAD)* veri seti.

- **Dosya:** [`HUMIRSentimentDatasets.csv`](HUMIRSentimentDatasets.csv)
- **Toplam satır sayısı:** 65.000 (`22.33 MB`, ayraç: `;`)
- **Şema:** `ReviewId;Type;Content;Class;Split;Fold`
- **İçerik dağılımı:**
  - `Hotel Review` (`otelpuan.com`): **11.600** yorum (5.800 `Positive`, 5.800 `Negative`)
  - `Movie Review` (`beyazperde.com`): **53.400** yorum (26.700 `Positive`, 26.700 `Negative`)
- **Not:** Bu veri seti ikili duygu etiketi (`Positive`/`Negative`) içerir; tarih ve 1–5 yıldız puanı bulunmadığı için `all_reviews_deduplicated.csv` dosyasına karıştırılmamış, ayrı bir ek kaynak olarak tutulmuştur. Yalnızca otel yorumlarını kullanmak için `Type == "Hotel Review"` filtresi uygulanmalıdır.

### Kaynak ve Atıf

- **Hugging Face:** https://huggingface.co/datasets/Alaettin/Humir-Sentiment-Datasets
- **Orijinal Proje Sayfası:** http://humirapps.cs.hacettepe.edu.tr/tsad.aspx
- **Akademik Yayın:** Uçan, A., Naderalvojoud, B., Sezer, E. A., & Sever, H. (2016). SentiWordNet for New Language: Automatic Translation Approach. *2016 12th International Conference on Signal-Image Technology & Internet-Based Systems (SITIS)*, 308–315. https://doi.org/10.1109/SITIS.2016.57
