# hotel-review-scraper

Türkçe otel yorumlarını (`YorumID, Yorum, Yorumtarihi, Rating`) birden fazla API sağlayıcısı ve tarayıcı otomasyonu üzerinden toplayan, çok kullanıcılı çakışma korumalı veri toplama aracı.

## Ekip Görev Dağılımı

Toplam 102 bölge sorgusu üç ekip üyesi arasında 34 / 34 / 34 olarak eşit dağıtılmıştır.

| Üye | Durum | Atanan Kapsam | Dokümantasyon |
|---|---|---|---|
| Adil | Tamamlandı (41.792 yorum) | Bursa, Sakarya, Afyonkarahisar, Yalova, Bolu (Serper + Playwright + HF) | [`adil-extracted-data/README.md`](adil-extracted-data/README.md) |
| Ayşegül | Tamamlandı (29.709 yorum) | Mersin, Çanakkale, Adana, Antalya (105 otel, Serper) | [`aysegul-extracted-data/README.md`](aysegul-extracted-data/README.md) |
| Metehan | Tamamlandı (29.732 yorum) | Muğla, Balıkesir, İzmir, Denizli, Aydın, Kütahya (125 otel, Serper) | [`metehan-extracted-data/README.md`](metehan-extracted-data/README.md) |
| Umut | Kısmen tamamlandı (30.136 yorum) | Ankara, Eskişehir, Konya, Kocaeli (93 otel, Serper). Kalan: İstanbul, Nevşehir, Trabzon, Kayseri, Rize, Ordu, Samsun, Bartın, Erzurum, Kars, Gaziantep, Şanlıurfa, Mardin, Van | [`umut-extracted-data/README.md`](umut-extracted-data/README.md) · [`talimat`](team_data/contributors/umut/README.md) |

## Gereksinimler

- Python 3.10 veya üzeri.
- Çekirdek API toplayıcıları yalnızca Python standart kütüphanesi ile çalışır; ek paket kurulumu gerekmez.
- Tarayıcı tabanlı toplama (`playwright_gmaps`) opsiyoneldir (`pip install playwright && playwright install chromium`).

## Kurulum ve Kullanım

### 1. Depoyu Klonlama

```bash
git clone https://github.com/jusiann/hotel-review-scraper.git
cd hotel-review-scraper
```

### 2. API Anahtarı Temini

Kredi kartı gerektirmeyen ücretsiz servisler:

- **Serper.dev** (2.500 kredi, önerilen): https://serper.dev/
- **SerpApi** (250 istek/ay): https://serpapi.com/users/sign_up
- **HasData** (1.000 kredi/ay): https://app.hasdata.com/
- **Outscraper** (500 yorum/ay): https://app.outscraper.com/
- **Apify** ($5/ay kredi): https://console.apify.com/
- **SearchApi.io** (100 istek): https://www.searchapi.io/

### 3. Uygulama Üzerinden Veri Toplama

```bash
python main.py
```

Menü adımları:

1. `1` — Profil ve API anahtarı yapılandırması:
   - Kullanıcı adını girin (`metehan`, `aysegul` veya `umut`). Şehir slotu kullanıcı adına göre otomatik atanır.
   - `SERPER_API_KEY` (ve varsa diğer anahtarları) girin. Değerler yalnızca yereldeki `.env` dosyasına yazılır; `.gitignore` kapsamındadır.
2. `2` — Veri toplama:
   - Kaynak olarak `serper` (veya birden fazla anahtar tanımlandıysa `all`) girin.
   - Yorum limiti için `Enter` ile varsayılan değeri (`40000`) onaylayın.
   - Çıktılar ham olarak `team_data/contributors/<kullanici>/` altına, tekilleştirilmiş teslim formatında ise `<kullanici>-extracted-data/all_reviews_deduplicated.csv` dosyasına yazılır.
3. `6` — Ortak çakışma kayıt defterini güncelleme (`team-sync`).
4. `0` — Çıkış.

### 4. Değişiklikleri Depoya Gönderme

```bash
git pull
python main.py team-sync
git add team_data/ <kullanici>-extracted-data/
git commit -m "Add <kullanici> hotel reviews"
git push
```

## Ekip Verilerini Birleştirme

Tüm ekip üyeleri verilerini gönderdikten sonra tekilleştirilmiş nihai teslim dosyası (`YorumID,Yorum,Yorumtarihi,Rating`) şu komutla oluşturulur:

```bash
git pull
python main.py team-merge
```

Çıktı: `team_data/export/team_otel_yorumlari.csv`

## Çakışma Önleme Mekanizması

- **Bölge ayrımı (`config/team_assignments.json`):** Her üye yalnızca kendisine atanan illerdeki sorguları çalıştırır.
- **Otel kaydı (`team_data/shared_registry/scraped_hotels.json`):** Daha önce taranmış otel ID ve URL bilgileri saklanır; kayıtlı oteller API kredisi tüketilmeden atlanır.
- **Yorum tekilleştirme (`team_data/shared_registry/seen_hashes.txt`):** Normalize edilmiş otel adı ve yorum metninden üretilen SHA-256 hash değerleri ile çapraz kaynak tekrarları engellenir.
- **İzole katkı klasörleri:** Her üye yalnızca kendi klasörüne yazdığı için Git birleştirme çakışması oluşmaz.

## Mevcut Veri Özeti (Toplam: 131.369 Tekil Otel Yorumu)

### Ekip Otel Yorumları (`YorumID,Yorum,Yorumtarihi,Rating`)

| Üye / Dosya | Tekil Yorum | Asıl Platform | Kapsam |
|---|---:|---|---|
| Adil — [`adil-extracted-data/all_reviews_deduplicated.csv`](adil-extracted-data/all_reviews_deduplicated.csv) | 41.792 | Google Maps Türkiye (2011–2026) | 1.547 tesis (Serper 31.569 + Playwright 7.128 + HF 3.095) |
| Metehan — [`metehan-extracted-data/all_reviews_deduplicated.csv`](metehan-extracted-data/all_reviews_deduplicated.csv) | 29.732 | Google Maps Türkiye (2013–2026) | 125 tesis (Muğla, Balıkesir, İzmir, Denizli, Aydın, Kütahya) |
| Ayşegül — [`aysegul-extracted-data/all_reviews_deduplicated.csv`](aysegul-extracted-data/all_reviews_deduplicated.csv) | 29.709 | Google Maps Türkiye (2013–2026) | 105 tesis (Mersin, Çanakkale, Adana, Antalya) |
| Umut — [`umut-extracted-data/all_reviews_deduplicated.csv`](umut-extracted-data/all_reviews_deduplicated.csv) | 30.136 | Google Maps Türkiye (2013–2026) | 93 tesis (Ankara, Eskişehir, Konya, Kocaeli; kısmi kapsam) |
| **Ekip Toplamı (Tekil)** | **131.369** | **Google Maps Türkiye** | **1.880 kayıtlı tesis, 0 çakışma** |

Birleşik ekip puan dağılımı (1–5): `1★: 14.083` | `2★: 4.076` | `3★: 6.343` | `4★: 11.984` | `5★: 94.883`.

### Ek Akademik Veri Seti (`HUMIRSentimentDatasets.csv`)

Dosya: [`adil-extracted-data/HUMIRSentimentDatasets.csv`](adil-extracted-data/HUMIRSentimentDatasets.csv) (65.000 satır, 22.33 MB, ayraç: `;`)

- **Kurum:** Hacettepe Üniversitesi HUMIR Laboratuvarı (*Turkish Sentiment Analysis Dataset — TSAD*)
- **İçerik:** 11.600 Türkçe otel yorumu (`Type == "Hotel Review"`, `otelpuan.com` kaynaklı) ve 53.400 Türkçe film yorumu (`Type == "Movie Review"`, `beyazperde.com` kaynaklı); `Positive`/`Negative` sınıflı.
- **Hugging Face:** https://huggingface.co/datasets/Alaettin/Humir-Sentiment-Datasets
- **Detaylar ve kaynakça:** [`adil-extracted-data/README.md`](adil-extracted-data/README.md)

## Testler

```bash
python -m unittest discover -s tests -v
```
