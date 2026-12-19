# Umut — Veri Toplama Talimatı (`umut`)

## Atanan Kapsam (34 Bölge)

- **İstanbul (12):** Sultanahmet, Fatih/Sirkeci, Taksim/Beyoğlu, Karaköy/Galata, Beşiktaş/Ortaköy, Şişli/Nişantaşı, Kadıköy/Moda, Bakırköy/Florya, Ataşehir, Sarıyer/Tarabya, Büyükada, Şile/Ağva
- **Nevşehir / Kapadokya (4):** Göreme, Ürgüp, Uçhisar, Avanos
- **İç Anadolu ve Marmara (6):** Ankara (Çankaya/Kızılay, Kızılcahamam termal), Kocaeli (Maşukiye/Kartepe), Eskişehir, Konya, Kayseri (Erciyes)
- **Karadeniz (6):** Trabzon (Merkez, Uzungöl), Rize (Ayder/Çamlıhemşin), Ordu, Samsun (Atakum), Bartın (Amasra)
- **Doğu ve Güneydoğu (6):** Erzurum (Palandöken), Kars (Sarıkamış), Gaziantep, Şanlıurfa, Mardin, Van

## 1. API Anahtarı

- https://serper.dev/ üzerinden ücretsiz hesap açıp API anahtarını alın (2.500 kredi, kredi kartı gerektirmez).
- İsteğe bağlı ek ücretsiz servisler: SerpApi (https://serpapi.com/users/sign_up), HasData (https://app.hasdata.com/), Outscraper (https://app.outscraper.com/).

## 2. Çalıştırma

```bash
python main.py
```

1. `1` yazıp Enter'a basın:
   - `Adınız`: `umut`
   - `Şehir slotu`: Enter (`umut` otomatik seçilir)
   - `Serper.dev`: API anahtarını yapıştırın, kullanılmayan diğer alanları Enter ile geçin.
2. `2` yazıp Enter'a basın:
   - `Kaynak`: `serper` (birden fazla API eklendiyse `all`)
   - `Maksimum yorum hedefi`: Enter (`40000`)
   - Daha önce taranan oteller otomatik atlanır. Ham çıktı `team_data/contributors/umut/`, derlenmiş teslim dosyası `umut-extracted-data/all_reviews_deduplicated.csv` altına yazılır.
   - İşlem yarıda kesilirse aynı komutla kaldığı otelden devam eder.
3. İşlem bitince `6` yazıp çakışma kayıt defterini güncelleyin, ardından `0` ile çıkın.

Alternatif tek satır komut:

```bash
python main.py run --source serper --contributor umut --team-slot umut --max-reviews 40000 --require-date
```

## 3. Depoya Gönderme

```bash
git pull
python main.py team-sync
git add team_data/ umut-extracted-data/
git commit -m "Add Umut hotel reviews"
git push
```
