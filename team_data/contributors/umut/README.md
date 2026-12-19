# 🏔️ Umut — Kişisel Veri Toplama Rehberi (`umut`)

Hoş geldin Umut! Sana özel atanan **34 İstanbul, Kapadokya, İç Anadolu, Karadeniz ve Doğu/Güneydoğu turizm bölgesinden** ücretsiz API'lerle ~25.000–35.000+ Türkçe otel yorumu toplayacaksın.

### 📍 Senin Atanan Bölgelerin (34 Bölge)
- **İstanbul (12):** Sultanahmet, Fatih/Sirkeci, Taksim/Beyoğlu, Karaköy/Galata, Beşiktaş/Ortaköy, Şişli/Nişantaşı, Kadıköy/Moda, Bakırköy/Florya, Ataşehir, Sarıyer/Tarabya, Büyükada, Şile/Ağva
- **Nevşehir / Kapadokya (4):** Göreme, Ürgüp, Uçhisar, Avanos
- **İç Anadolu & Marmara (6):** Ankara (Çankaya/Kızılay, Kızılcahamam termal), Kocaeli (Maşukiye/Kartepe), Eskişehir, Konya, Kayseri (Erciyes)
- **Karadeniz (6):** Trabzon (Merkez, Uzungöl), Rize (Ayder/Çamlıhemşin), Ordu, Samsun (Atakum), Bartın (Amasra)
- **Doğu & Güneydoğu (6):** Erzurum (Palandöken), Kars (Sarıkamış), Gaziantep, Şanlıurfa, Mardin, Van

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
   - `Adınız`: **`umut`** yaz, Enter'a bas.
   - `Şehir slotu (varsayılan: umut)`: Sadece **Enter**'a bas (otomatik `umut` seçilir!).
   - `Serper.dev`: Kopyaladığın API anahtarını yapıştır, Enter'a bas.
   - Diğer API'leri almadıysan boş bırakıp **Enter** ile geç.
2. Menüde **`2`** yazıp Enter'a bas *(Yorum Toplamayı Başlat)*:
   - `Kaynak`: **`serper`** yaz (başka API de eklediysen **`all`** yaz), Enter'a bas.
   - `Maksimum yorum hedefi`: **Enter**'a bas (`40000`).
   - Uygulama Adil'in çektiği otelleri otomatik atlar ve sadece senin 34 bölgende tarama yapar. Çıktıların otomatik olarak hem ham (`team_data/contributors/umut/`) hem de temiz teslim formatında (**`umut-extracted-data/all_reviews_deduplicated.csv`**) kaydedilir!
   - *(Yarıda kesilirse merak etme, her otelden sonra anlık kaydeder; tekrar `2` dediğinde kaldığı yerden devam eder.)*
3. Çekim bitince menüde **`6`** yazıp Enter'a bas *(Çakışma kayıt defterini günceller)*.
4. Çıkmak için **`0`** yaz.

---

### Adım 3 — Verini GitHub'a Gönder
```bash
git pull
python main.py team-sync
git add team_data/ umut-extracted-data/
git commit -m "Add Umut hotel reviews (Istanbul, Cappadocia, Black Sea & East)"
git push
```

*(İpucu: Menü yerine tek komutla doğrudan çalıştırmak istersen:)*
```bash
python main.py run --source serper --contributor umut --team-slot umut --max-reviews 40000 --require-date
```
