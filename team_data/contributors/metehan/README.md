# Metehan — Veri Toplama Talimatı (`metehan`)

## Atanan Kapsam (34 Bölge)

- **Muğla (17):** Bodrum (Merkez, Gümbet, Bitez, Turgutreis, Yalıkavak, Türkbükü, Torba, Gündoğan), Fethiye (Ölüdeniz, Çalış), Göcek, Dalyan, Marmaris (Merkez, İçmeler, Turunç), Datça, Akyaka
- **İzmir (8):** Çeşme (Alaçatı, Ilıca), Konak/Alsancak, Karşıyaka, Urla, Seferihisar/Sığacık, Foça, Dikili
- **Balıkesir (4):** Ayvalık (Cunda, Sarımsaklı), Edremit/Akçay/Altınoluk, Avşa/Erdek
- **Aydın (3):** Kuşadası, Davutlar/Güzelçamlı, Didim/Altınkum
- **Denizli (1):** Pamukkale/Karahayıt termal
- **Kütahya (1):** Kütahya termal

## 1. API Anahtarı

- https://serper.dev/ üzerinden ücretsiz hesap açıp API anahtarını alın (2.500 kredi, kredi kartı gerektirmez).
- İsteğe bağlı ek ücretsiz servisler: SerpApi (https://serpapi.com/users/sign_up), HasData (https://app.hasdata.com/), Outscraper (https://app.outscraper.com/).

## 2. Çalıştırma

```bash
python main.py
```

1. `1` yazıp Enter'a basın:
   - `Adınız`: `metehan`
   - `Şehir slotu`: Enter (`metehan` otomatik seçilir)
   - `Serper.dev`: API anahtarını yapıştırın, kullanılmayan diğer alanları Enter ile geçin.
2. `2` yazıp Enter'a basın:
   - `Kaynak`: `serper` (birden fazla API eklendiyse `all`)
   - `Maksimum yorum hedefi`: Enter (`40000`)
   - Daha önce taranan oteller otomatik atlanır. Ham çıktı `team_data/contributors/metehan/`, derlenmiş teslim dosyası `metehan-extracted-data/all_reviews_deduplicated.csv` altına yazılır.
   - İşlem yarıda kesilirse aynı komutla kaldığı otelden devam eder.
3. İşlem bitince `6` yazıp çakışma kayıt defterini güncelleyin, ardından `0` ile çıkın.

Alternatif tek satır komut:

```bash
python main.py run --source serper --contributor metehan --team-slot metehan --max-reviews 40000 --require-date
```

## 3. Depoya Gönderme

```bash
git pull
python main.py team-sync
git add team_data/ metehan-extracted-data/
git commit -m "Add Metehan hotel reviews"
git push
```
