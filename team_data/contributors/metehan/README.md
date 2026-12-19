# 🧭 Metehan — Kişisel Veri Toplama Rehberi (`metehan`)

Hoş geldin Metehan! Sana özel atanan **34 Ege & Termal turizm bölgesinden** ücretsiz API'lerle ~25.000–35.000+ Türkçe otel yorumu toplayacaksın.

### 📍 Senin Atanan Bölgelerin (34 Bölge)
- **Muğla (17):** Bodrum (Merkez, Gümbet, Bitez, Turgutreis, Yalıkavak, Türkbükü, Torba, Gündoğan), Fethiye (Ölüdeniz, Çalış), Göcek, Dalyan, Marmaris (Merkez, İçmeler, Turunç), Datça, Akyaka
- **İzmir (8):** Çeşme (Alaçatı, Ilıca), Konak/Alsancak, Karşıyaka, Urla, Seferihisar/Sığacık, Foça, Dikili
- **Balıkesir (4):** Ayvalık (Cunda, Sarımsaklı), Edremit/Akçay/Altınoluk, Avşa/Erdek
- **Aydın (3):** Kuşadası, Davutlar/Güzelçamlı, Didim/Altınkum
- **Denizli (1):** Pamukkale/Karahayıt termal
- **Kütahya (1):** Kütahya termal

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
   - `Adınız`: **`metehan`** yaz, Enter'a bas.
   - `Şehir slotu (varsayılan: metehan)`: Sadece **Enter**'a bas (otomatik `metehan` seçilir!).
   - `Serper.dev`: Kopyaladığın API anahtarını yapıştır, Enter'a bas.
   - Diğer API'leri almadıysan boş bırakıp **Enter** ile geç.
2. Menüde **`2`** yazıp Enter'a bas *(Yorum Toplamayı Başlat)*:
   - `Kaynak`: **`serper`** yaz (başka API de eklediysen **`all`** yaz), Enter'a bas.
   - `Maksimum yorum hedefi`: **Enter**'a bas (`40000`).
   - Uygulama Adil'in çektiği otelleri otomatik atlar ve sadece senin 34 bölgende tarama yapar. Çıktıların otomatik olarak hem ham (`team_data/contributors/metehan/`) hem de temiz teslim formatında (**`metehan-extracted-data/all_reviews_deduplicated.csv`**) kaydedilir!
   - *(Yarıda kesilirse merak etme, her otelden sonra anlık kaydeder; tekrar `2` dediğinde kaldığı yerden devam eder.)*
3. Çekim bitince menüde **`6`** yazıp Enter'a bas *(Çakışma kayıt defterini günceller)*.
4. Çıkmak için **`0`** yaz.

---

### Adım 3 — Verini GitHub'a Gönder
```bash
git pull
python main.py team-sync
git add team_data/ metehan-extracted-data/
git commit -m "Add Metehan hotel reviews (Aegean & Thermal)"
git push
```

*(İpucu: Menü yerine tek komutla doğrudan çalıştırmak istersen:)*
```bash
python main.py run --source serper --contributor metehan --team-slot metehan --max-reviews 40000 --require-date
```
