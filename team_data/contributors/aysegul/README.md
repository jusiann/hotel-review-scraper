# Ayşegül — Veri Toplama Talimatı (`aysegul`)

## Atanan Kapsam (34 Bölge)

- **Antalya (27):** Lara, Kundu, Konyaaltı, Kaleiçi, Belek, Boğazkent, Side (Merkez, Evrenseki, Çolaklı, Kumköy), Manavgat (Titreyengöl, Kızılağaç), Kemer (Merkez, Göynük, Beldibi, Kiriş, Çamyuva, Tekirova), Alanya (Merkez, Mahmutlar, Konaklı, Avsallar/İncekum, Okurcalar), Kaş, Kalkan, Olimpos/Çıralı, Adrasan
- **Çanakkale (4):** Bozcaada, Gökçeada, Assos/Küçükkuyu, Merkez
- **Mersin (2):** Kızkalesi, Merkez
- **Adana (1):** Adana merkez

Not: Yabancı dil ağırlıklı tesislerde düşük Türkçe oranı algılandığında uygulama gereksiz kredi harcamadan otomatik olarak sonraki tesise geçer.

## 1. API Anahtarı

- https://serper.dev/ üzerinden ücretsiz hesap açıp API anahtarını alın (2.500 kredi, kredi kartı gerektirmez).
- İsteğe bağlı ek ücretsiz servisler: SerpApi (https://serpapi.com/users/sign_up), HasData (https://app.hasdata.com/), Outscraper (https://app.outscraper.com/).

## 2. Çalıştırma

```bash
python main.py
```

1. `1` yazıp Enter'a basın:
   - `Adınız`: `aysegul`
   - `Şehir slotu`: Enter (`aysegul` otomatik seçilir)
   - `Serper.dev`: API anahtarını yapıştırın, kullanılmayan diğer alanları Enter ile geçin.
2. `2` yazıp Enter'a basın:
   - `Kaynak`: `serper` (birden fazla API eklendiyse `all`)
   - `Maksimum yorum hedefi`: Enter (`40000`)
   - Daha önce taranan oteller otomatik atlanır. Ham çıktı `team_data/contributors/aysegul/`, derlenmiş teslim dosyası `aysegul-extracted-data/all_reviews_deduplicated.csv` altına yazılır.
   - İşlem yarıda kesilirse aynı komutla kaldığı otelden devam eder.
3. İşlem bitince `6` yazıp çakışma kayıt defterini güncelleyin, ardından `0` ile çıkın.

Alternatif tek satır komut:

```bash
python main.py run --source serper --contributor aysegul --team-slot aysegul --max-reviews 40000 --require-date
```

## 3. Depoya Gönderme

```bash
git pull
python main.py team-sync
git add team_data/ aysegul-extracted-data/
git commit -m "Add Aysegul hotel reviews"
git push
```
