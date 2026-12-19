# 🏨 Turkish Hotel Review Scraper — Ekip Uygulaması

4 kişilik ekip (**Adil, Metehan, Ayşegül, Umut**) için hazırlanmış, **ücretsiz API'lerle** çakışmasız Türkçe otel yorumu (`YorumID, Yorum, Yorumtarihi, Rating`) toplama uygulaması.

---

## 👥 Ekip Görev Dağılımı & Kişisel Rehberler (Tıkla ve Başla!)

Kalan **102 turizm bölgesi** 3 ekip arkadaşına **34 / 34 / 34** tam eşit bölünmüştür. Herkes kendi rehberine tıklayıp adımları birebir uygulayabilir:

| Ekip Üyesi | Durum | Atanan Bölge | Kişisel Adım Adım Rehber |
|---|---|---|---|
| **Adil** | ✅ Tamamlandı (**41.792 yorum**) | Bursa, Sapanca, Afyon, Yalova, Bolu (+ Playwright & HF) | [Adil'in Verileri (`adil-extracted-data/`)](adil-extracted-data/README.md) |
| **Metehan** | ⏳ Sıra Sende | **34 bölge** (Muğla, İzmir, Balıkesir, Aydın, Denizli, Kütahya) | 👉 [Metehan'ın Rehberi](team_data/contributors/metehan/README.md) |
| **Ayşegül** | ⏳ Sıra Sende | **34 bölge** (Antalya tüm beldeler, Çanakkale, Mersin, Adana) | 👉 [Ayşegül'ün Rehberi](team_data/contributors/aysegul/README.md) |
| **Umut** | ⏳ Sıra Sende | **34 bölge** (İstanbul, Kapadokya, Ankara, Karadeniz, Doğu/Güneydoğu) | 👉 [Umut'un Rehberi](team_data/contributors/umut/README.md) |

---

## 🚀 4 Adımda Yorum Toplamaya Başla (Herkes İçin Ortak Akış)

### 1️⃣ Projeyi Bilgisayarına İndir
> Python 3.10+ yüklü olması yeterlidir. **Hiçbir `pip install` gerekmez!** (Sadece Playwright istersen opsiyoneldir.)

```bash
git clone https://github.com/jusiann/hotel-review-scraper.git
cd hotel-review-scraper
```

### 2️⃣ Ücretsiz API Anahtarını Al (Kredi Kartı GEREKMEZ)
En çok yorumu tek başına **Serper.dev** verir (~25.000–35.000 Türkçe otel yorumu!):

1. **Serper.dev** (⭐ Öncelikli — **2.500 ücretsiz kredi**, kredi kartı yok): https://serper.dev/ → Üye ol → Dashboard'dan `API Key` kopyala.
2. İstersen ekstra ücretsiz anahtarlar da alabilirsin (hepsi kredi kartsız):
   - **SerpApi** (250 arama/ay): https://serpapi.com/users/sign_up
   - **HasData** (1.000 kredi/ay): https://app.hasdata.com/
   - **Outscraper** (500 yorum/ay): https://app.outscraper.com/
   - **Apify** (\$5/ay kredi): https://console.apify.com/
   - **SearchApi.io** (100 arama): https://www.searchapi.io/

### 3️⃣ Uygulamayı Çalıştır (`1` → `2` → `6`)
Terminale sadece şunu yaz:

```bash
python main.py
```

Açılan menüde sırasıyla şu tuşlara bas:

1. **`1` yazıp Enter'a bas** *(Öğrenci Profili & API Anahtarları Ayarla)*:
   - Adını yaz: `metehan` / `aysegul` / `umut`
   - Şehir slotu otomatik gelir, **Enter**'a bas.
   - `Serper.dev` satırına kopyaladığın API anahtarını yapıştır (diğerlerini almadıysan boş bırakıp **Enter** ile geç).
   - *(Merak etme: API anahtarın sadece senin bilgisayarındaki `.env` dosyasına kaydedilir, GitHub'a **asla** gitmez!)*
2. **`2` yazıp Enter'a bas** *(Yorum Toplamayı Başlat)*:
   - Kaynak sorunca **`serper`** yazıp Enter'a bas *(birden fazla API eklediysen `all` yazabilirsin)*.
   - Maksimum yorum sorunca **Enter**'a bas (varsayılan `40000`).
   - Uygulama Adil'in ve diğer arkadaşlarının çektiği otelleri **otomatik atlar**, sadece senin 34 bölgende tarama yapar ve bitince ana dizinde kendi adına temiz teslim dosyanı otomatik oluşturur: **`<adin>-extracted-data/all_reviews_deduplicated.csv`**!
3. Çekim bitince **`6` yazıp Enter'a bas** *(Çakışma Kayıt Defterini Güncelle)*.
4. Çıkmak için **`0`** yaz.

### 4️⃣ Topladığın Veriyi GitHub'a Gönder
```bash
git pull
python main.py team-sync
git add team_data/ <adin>-extracted-data/
git commit -m "Add <adin> hotel reviews"
git push
```

---

## 🧩 4 Kişinin Verisini Tek Teslim CSV'sinde Birleştirme

Herkes `git push` yaptıktan sonra herhangi biriniz şu 2 komutu çalıştırır:

```bash
git pull
python main.py team-merge
```

Otomatik olarak tüm ekip üyelerinin verileri tekilleştirilir ve hocanın istediği kesin formatta (**`YorumID,Yorum,Yorumtarihi,Rating`**) şu dosyaya kaydedilir:
- `team_data/export/team_otel_yorumlari.csv`

---

## 🛡️ Çakışma Koruması Nasıl Çalışıyor?

- **Ayrı klasörler:** Her öğrenci yalnızca `team_data/contributors/<adin>/` klasörüne yazar → Git'te dosya çakışması oluşmaz.
- **Ortak otel kaydı (`team_data/shared_registry/scraped_hotels.json`):** Bir öğrencinin çektiği otel ID/URL/adı kaydedilir; diğer öğrenci o otele gelince **API kredisi harcamadan atlar**.
- **Ortak yorum hash'i (`team_data/shared_registry/seen_hashes.txt`):** Aynı yorum farklı bir kaynaktan gelse bile ikinci kez kaydedilmez.

---

## 📊 Depoda Şu An Hazır Olan Veri (`adil-extracted-data/`)

Adil'in 3 bağımsız kaynaktan toplayıp tekilleştirdiği tüm yorumlar tek bir temiz CSV dosyasında birleştirilmiştir:

- **[`adil-extracted-data/all_reviews_deduplicated.csv`](adil-extracted-data/all_reviews_deduplicated.csv)** — **41.792 tekil Türkçe otel yorumu** (`15.48 MB`, `YorumID,Yorum,Yorumtarihi,Rating`, 0 çakışma)

| Bileşen (Birleştirilmiş) | Toplam Yorum | Asıl Kaynak | Erişim Aracısı | Kapsam |
|---|---:|---|---|---|
| Serper API | **31.569** | Google Maps Türkiye *(2011–2026)* | Serper.dev API | 5 şehir, 100 otel |
| Playwright | **7.128** | Google Maps Türkiye *(2012–2026)* | Playwright (Chromium) | 17 şehir, 1.440 otel |
| Hugging Face | **3.095** | Google Maps Türkiye *(2017–2025)* | `opdullah/turkish-google-maps-reviews` | Türkiye geneli otel filtresi |
| **Toplam (Tek CSV)** | **41.792** | **Google Maps Türkiye** | **3 bağımsız kaynak (0 çakışma)** | **1.547 benzersiz tesis** |
