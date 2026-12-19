# ☀️ Ayşegül — Kişisel Veri Toplama Rehberi (`aysegul`)

Hoş geldin Ayşegül! Sana özel atanan **34 Akdeniz & Kuzey Ege turizm bölgesinden** ücretsiz API'lerle ~25.000–35.000+ Türkçe otel yorumu toplayacaksın.

### 📍 Senin Atanan Bölgelerin (34 Bölge)
- **Antalya (27):** Lara, Kundu, Konyaaltı, Kaleiçi, Belek, Boğazkent, Side (Merkez, Evrenseki, Çolaklı, Kumköy), Manavgat (Titreyengöl, Kızılağaç), Kemer (Merkez, Göynük, Beldibi, Kiriş, Çamyuva, Tekirova), Alanya (Merkez, Mahmutlar, Konaklı, Avsallar/İncekum, Okurcalar), Kaş, Kalkan, Olimpos/Çıralı, Adrasan
- **Çanakkale (4):** Bozcaada, Gökçeada, Assos/Küçükkuyu, Merkez
- **Mersin (2):** Kızkalesi, Merkez
- **Adana (1):** Adana merkez otelleri

*(Not: Antalya'daki bazı otellerde Rusça/Almanca yorum fazla olabiliyor; uygulama bunu otomatik algılayıp düşük Türkçe oranlı otelleri kredi harcamadan atlıyor ve yerli turist ağırlıklı otellere geçiyor!)*

---

### Adım 1 — Ücretsiz API Anahtarını Al (2 Dakika, Kredi Kartı Yok)
1. **https://serper.dev/** adresine gir, ücretsiz kayıt ol (**2.500 ücretsiz kredi**).
2. Sol menüden **API Key**'ini kopyala.
3. *(Opsiyonel ekstra yorum için)* İstersen şunlardan da ücretsiz key alabilirsin:
   - SerpApi (250/ay): https://serpapi.com/users/sign_up
   - HasData (1.000 kredi/ay): https://app.hasdata.com/
   - Outscraper (500 yorum/ay): https://app.outscraper.com/

---

### Adım 2 — Uygulamayı Aç ve Sırayla `1` → `2` → `6` Yap

Proje klasöründe terminali aç ve şunu yaz:
```bash
python main.py
```

1. Menüde **`1`** yazıp Enter'a bas *(Profil & API Ayarları)*:
   - `Adınız`: **`aysegul`** yaz, Enter'a bas.
   - `Şehir slotu (varsayılan: aysegul)`: Sadece **Enter**'a bas (otomatik `aysegul` seçilir!).
   - `Serper.dev`: Kopyaladığın API anahtarını yapıştır, Enter'a bas.
   - Diğer API'leri almadıysan boş bırakıp **Enter** ile geç.
2. Menüde **`2`** yazıp Enter'a bas *(Yorum Toplamayı Başlat)*:
   - `Kaynak`: **`serper`** yaz (başka API de eklediysen **`all`** yaz), Enter'a bas.
   - `Maksimum yorum hedefi`: **Enter**'a bas (`40000`).
   - Uygulama Adil'in çektiği otelleri otomatik atlar ve sadece senin 34 bölgende tarama yapar. Çıktıların otomatik olarak hem ham (`team_data/contributors/aysegul/`) hem de temiz teslim formatında (**`aysegul-extracted-data/all_reviews_deduplicated.csv`**) kaydedilir!
   - *(Yarıda kesilirse merak etme, her otelden sonra anlık kaydeder; tekrar `2` dediğinde kaldığı yerden devam eder.)*
3. Çekim bitince menüde **`6`** yazıp Enter'a bas *(Çakışma kayıt defterini günceller)*.
4. Çıkmak için **`0`** yaz.

---

### Adım 3 — Verini GitHub'a Gönder
```bash
git pull
python main.py team-sync
git add team_data/ aysegul-extracted-data/
git commit -m "Add Aysegul hotel reviews (Antalya & Canakkale & South)"
git push
```

*(İpucu: Menü yerine tek komutla doğrudan çalıştırmak istersen:)*
```bash
python main.py run --source serper --contributor aysegul --team-slot aysegul --max-reviews 40000 --require-date
```
