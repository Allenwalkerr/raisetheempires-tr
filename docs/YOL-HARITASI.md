# Yol haritası (12 Kasım 2026)

Bu belge, oyuna bundan sonra ne ekleneceğini ölçüme dayanarak sıralar. Bütün sayılar
`python docs/denetim/hesap/yol-haritasi/olcum.py` ile yeniden üretilebilir; istemci iddiaları bayt kodundan
(`turkce/araclar/abc.py`), oyun kuralları `assets/29oct2012/gameSettings_with_fixes.xml`'den okunmuştur.
Doğrulanamayan her şey "doğrulanamadı" diye yazılıdır.

## 1. Ne bulduk

### 1.1 Oyunun savunma yarısı karşısında tehdit olmadan duruyor
Oyuncunun kendi adasına hiçbir kod işgal yazmıyor. `pvp.invaders`'a yeni işgal yazan tek satır
`empires-server.py` `occupation_place_response` içinde (ölçüm 5): o da oyuncunun **saldırdığı** adaya yazar.
`sunucu/defense_tower.py` başındaki not da aynısını söylüyor: "no bot code writes to pvp.invaders of the player".
Sonuç: Savunma Kulesi, Elçilik kalkanı, işgali püskürtme, mürettebatla savunma, kalkan (`pvp_immunity`) çalışıyor
ama oyuncuyu tehdit eden kimse yok. Oyunun çekirdek döngüsünün (kur, büyüt, saldır, **savun**) bir ayağı eksik.

### 1.2 İstemcinin 198 sunucu çağrısından 110'u boş cevaplanıyor
- İstemci 198 farklı AMF çağrısı yapıyor; sunucunun 196'sında dalı var (eksik: iki "reklam izle" çağrısı).
- 196 dalın 110'u yalnızca `dummy_response()` dönüyor. Bunların bir kısmı zararsız "gördüm" bildirimi; ama 54'ü veri
  ya da işlem bekleyen türden (`get…`, `load…`, `buy…`, `complete…`). Bütün sistemler bu yüzden kapalı: İttifak
  (17 çağrı), Dünya Hakimiyeti (5), Ölüm Maçı (4), Mini oyun (4), liderlik tablosu, esir kampı, gizemli birim...
- Liderlik tablosu özel bir durum: istemci her açılışta ister (`TInitUser` → `LeaderboardManager.init` →
  `TGetLeaderBoard`), sunucu boş döner.

### 1.3 İstemcide 148 deney anahtarı var, sunucu 19'unu açıyor
Zynga özellikleri `ExperimentsManager`'daki anahtarlarla açıp kapatıyordu. 148 sabitin 19'u girişte gönderiliyor
(`empires-server.py`, `"experiments"`). Çoğu küçük fiyat ya da görünüm denemesi; ama bazıları bütün bir sistemin
ana anahtarı (`empire_domination_master`, `empire_prisoncamp_master`, `empire_buildable_zcollider_master`...).

### 1.4 Hangi sistem açılabilir: kod, dosya ve veri
Ölçüm 3: sistemin istemci kodu, kodun düz metin olarak istediği pencere dosyaları ve arşivde olup olmadıkları.

| Sistem | İstemci kodu (satır) | Dosya var / istenen | Oyunculara açılmış mıydı? | Karar |
|---|---|---|---|---|
| Dünya Hakimiyeti | 11 017 | 8/10 (eksik: yorum ve mesaj geçmişi) | Evet, Şubat 2012 [1][2] | **Açılabilir** |
| Liderlik tablosu | 7 319 | 2/2 | Evet, Ağustos 2011 [3] | **Açılabilir** |
| Süper maden | 3 699 | 2/2 | Bilinmiyor | İncelenecek |
| Gizemli birim | 1 860 | 1/1 | Bilinmiyor | İncelenecek |
| Harikalar | 539 | 2/2 | Kaynak bulunamadı | İncelenecek |
| Z-Çarpıştırıcı / Üreteç | 219 | 1/1 | Kaynak bulunamadı | İncelenecek |
| Ölüm Maçı | 6 218 | 2/3 (eksik: yükleme ekranı) | Kaynak bulunamadı | Sonraya |
| Esir Kampı | 2 363 | 1/2 (eksik: **ana pencere**) | Kaynak bulunamadı | Açılamaz |
| İstihbarat Karargâhı | 2 779 | 1/3 | Bilinmiyor | Açılamaz |
| Kara Borsa | 3 700 | 1/3 (eksik: **ana pencere**) | Kaynak bulunamadı | Açılamaz |
| İttifak / Klan | 20 840 | 5/15 | Bilinmiyor | Açılamaz |
| Enerji vericisi | 1 958 | 0/2 | Bilinmiyor | Açılamaz |
| Çekiliş | 5 688 | 1/4 | Bilinmiyor | Açılamaz |

"Açılamaz": istemcinin açacağı pencere dosyası arşivde yok; görsel kuralı gereği yerine biz çizemeyiz. Dosyalar bir
gün bulunursa yeniden değerlendirilir. Sınır: dosya sayımı yalnızca kodda düz metin geçen yolları kapsar.

Dünya Hakimiyeti'nin kuralları oyunun verisinde eksiksiz: 150 rütbe eşiği (`<dominance><rank requiredDominance>`),
kazanç tabloları (`dominanceGainWin`, `dominanceGainRevenge`, `dominanceCapParticipation`) ve 31 ayrı denge değeri
(`DominanceMinLevel`, `DominationDefaultDefenceForce0..2`, kayıp yüzdeleri...). Kuralları uydurmamız gerekmiyor.
Not: 2012 haberleri en yüksek rütbeyi 100 diye yazıyor [1]; bizim verimizde 150 rütbe var. Geçerli olan oyunun verisi.

### 1.5 Elimizde hazır temel var
- `sunucu/bot_empires.py`: savaş motoruyla ölçülerek dengelenmiş botlar (oyuncunun seviyesindeki bota karşı
  yaklaşık %50 kazanma; `docs/denetim/hesap/savas/bot_denge.py`). Hakimiyet rakipleri ve akınlar bunun üzerine kurulur.
- `sunucu/save_engine.py`: her kayıt için son 20 yedek (`backups.db`), ama ekranı yok.
- 599 test, emülatör düzeneği (`turkce/araclar/emulator/`), bayrakla açılan özellikler (`RaiseTheEmpires.ini`).

## 2. Nasıl sıraladık

Her aday için: **Etki** (oyuncuya katkı, 1–5), **Güven** (kanıt gücü: istemci kodu + dosyalar + oyunun verisi +
yayın kaydı; 0,3–1,0), **Emek** (tahmini çalışma oturumu: 1, 2, 3, 5, 8).
**Puan = Etki × Güven × 10 / Emek.** Emek bir tahmindir; tasarım notu yazılınca güncellenir.

| Kod | Aday | Etki | Güven | Emek | Puan |
|---|---|---|---|---|---|
| E | Yedek "zaman makinesi" + indir/yükle | 3 | 1,0 | 2 | 15,0 |
| B | Liderlik tablosu (botlarla) | 3 | 0,8 | 2 | 12,0 |
| F | "Sen yokken" + imparatorluk günlüğü | 3 | 1,0 | 3 | 10,0 |
| A | Bot akınları: oyuncu işgal edilir | 5 | 0,8 | 5 | 8,0 |
| D | Bayram takvimi + Türk birimleri + sezon paketleri | 4 | 0,6 | 3 | 8,0 |
| C | Dünya Hakimiyeti | 5 | 0,8 | 8 | 5,0 |
| G | Dosyası tam yayınlanmamışlar (her biri) | 2 | 0,5 | 3 | 3,3 |
| K | Hız seçici | 2 | 0,3 | 2 | 3,0 |
| H | Ölüm Maçı | 3 | 0,4 | 5 | 2,4 |
| L | Ev içi çok oyunculu (aynı evde iki oyuncu) | 4 | 0,4 | 8 | 2,0 |

Puan tek ölçü değil: F'nin içeriği A'dan gelir, C de A ve B'nin üzerine kurulur. Sıra bu bağımlılıklarla düzeltildi.

## 3. Yol haritası

### Faz 1: Güven ve hızlı kazanç
1. **E. Yedek zaman makinesi:** `backups.db`'deki yedekleri tarih listesiyle gösteren sayfa; seçileni geri getirme
   (önce şimdiki hâlin yedeği). Yanına tek tıkla indir/yükle (SHA-256 özetli dosya; socialempires-tr `kayit_yedek.py`
   gibi, ama bizdeki yedek veritabanının üzerine).
2. **B. Liderlik tablosu:** `getLeaderboards`'a gerçek cevap: oyuncu ve botlar, tablolar oyunun kendi tanımlarından
   (veride 85 yerde `leaderboardId`: 53 `campaign`, 32 `campaign2`, yani sefer ilerlemesi tabloları). Önce
   istemcinin beklediği yapı bayt kodundan okunur.

### Faz 2: Çekirdek döngüyü tamamlamak
3. **A. Bot akınları:** botlar oyuncunun adasına işgal yerleştirir; oyuncu oyunun kendi püskürtme akışıyla savunur.
   Savunma Kulesi, kalkan, mürettebat ve Elçilik bununla anlam kazanır. Kurallar:
   - saatte en çok bir akın (socialempires-tr KAR-30'un dersi), kalkan varken akın yok;
   - yağma oranı ve tavanı oyunun verisinden;
   - bayrakla kapalı başlar; "akın sıklığı" ayarı;
   - önce kanıt: istemcinin kendi adasında işgalciyi nasıl gösterdiği emülatörde denenir. Bugün bunu yalnızca ikinci
     bir yerel kaydın saldırısı tetikliyor (doğrulanamadı: emülatörde denenmedi).
4. **F. "Sen yokken" ve günlük:** dönüşte akınlar, kazanılan/kaybedilen, üretimi hazır binalar. Yalnızca gerçek
   olaylar, yalnızca oyunun resimleri.

### Faz 3: Türk kimliği ve canlı takvim
5. **D.** Bayram takvimi: Ramazan ve Kurban hesapla (Diyanet ölçütü), milli bayramlar sabit.
   - Bayramda oyunun kendi Türk içeriği: UL40 Türk Piyadesi, UA48 Türk F16, BB16 Türk Ordusu Karargâhı, DB07.
     Veride Türk binasının fiyat ve parça deney anahtarları da var (`empire_buildable_turk_building_price/_parts`).
   - Mevsimde oyunun kendi `Season_*` paketleri; Sınırlı Seri Fabrikası'nın dönüşü takvime bağlanır.
   - Önce: mağazada görünürlüğün nasıl belirlendiği bayt kodundan okunur (doğrulanamadı).

### Faz 4: Büyük sistem
6. **C. Dünya Hakimiyeti:** rütbe, savunma gücü, rakip listesi (botlar, rütbeye göre), intikam listesi. Kurallar
   oyunun verisinden; rakipler `bot_empires`'ten; tablo B'den. Eksik iki pencere (yorum, mesaj geçmişi) kapalı kalır.
   Önce dikey dilim: bir rakip, bir savaş, puan değişimi; sonra liste, rütbe kilitleri, intikam.

### Faz 5: Arkeoloji (yayınlanmamış içerik), her biri ayrı
7. **G.** Süper maden, Gizemli birim, Harikalar, Z-Çarpıştırıcı: her biri önce bir sayfalık envanter (sınıflar,
   çağrılar, veri, pencereler). Ancak "tamam" çıkarsa yapılır.

### Ertelenenler ve yapılmayacaklar
- **Sonra:** H (Ölüm Maçı, yükleme ekranı eksik), K (hız; istemcinin süreleri nereden okuduğu doğrulanmadı),
  L (ev içi çok oyunculu; büyük iş).
- **Yapılmaz:** Esir Kampı, Kara Borsa'nın kendi penceresi, İttifak, Enerji vericisi, Çekiliş (pencere dosyaları
  yok). Kendi çizdiğimiz görsel yok, API anahtarı yok, internete bağlı çok oyunculu yok.

## 4. socialempires-tr'den ne alınır, nasıl daha iyi yapılır

| Orada | Burada |
|---|---|
| Bot dünyası haber şeridinde yaşıyor | Botlar oyunun kendi işgal sistemiyle adana gelir (A); savaş motoruyla ölçülmüş denge zaten var. |
| Bot yardımı günde bir | Bizde parça isteği anında ve sınırsız (`part_request_response`); A'dan sonra bot komşuların günlük sınırlı yardımına çevrilir. Oyunun kendi sınırları XML'den okunur. |
| Kendi bayram hedefleri | Oyunun kendi sezon paketleri, etkinlik binaları ve Türk içeriğiyle (D). |
| Günlük yedek, indir/yükle | Var olan `backups.db`'nin üzerine tarih seçmeli geri dönüş (E). |
| Haftalık turnuva, Elo | Oyunun kendi liderlik tablosu (B) ve Dünya Hakimiyeti rütbesi (C): uydurma bir sıralama yerine oyunun yayınlanmış sistemleri. |
| "Sen yokken" | Gerçek akınlardan beslenir (F, A'dan sonra). |

## 5. Her özellik nasıl yapılır (kalite kapıları)

1. **Tasarım notu** (koddan önce): amaç; istemci kanıtı (sınıf.metot@konum); oyunun verisi; kayda ne eklenir ve eski
   kayıtlar nasıl göçer; bayrak; riskler; emülatör senaryosu.
2. **Dikey dilim:** en küçük oynanabilir parça önce; sonra genişletme.
3. **Bayrak:** kapalı başlar (`RaiseTheEmpires.ini [Features]`); kapatınca kayıt bozulmaz (testle sabit).
4. **Testler:** beklenen değer istemciden ya da XML'den; hata koda bilerek konunca başarısız olmalı.
5. **Ölçüm:** savaş dengesi `bot_denge.py` gibi benzetimle; akın ve yağma için ekonomi benzetimi (saatte kazanılan ve
   kaybedilen kaynak).
6. **Emülatör senaryosu** ve **bağımsız denetçi**; en sonda kullanıcının oyun denemesi.

## 6. Doğrulanamayanlar
- Akın: istemcinin oyuncunun kendi adasında işgalciyi göstermesi (emülatörde denenecek).
- Türk birimlerinin mağazada görünürlüğü; hız seçicinin mümkün olup olmadığı.
- Süper maden, Gizemli birim, Harikalar, Z-Çarpıştırıcı'nın yayınlanıp yayınlanmadığı (kaynak bulunamadı).
- Web kaynaklarına yalnızca arama özetleriyle bakıldı; sayfaların tamamı bu oturumun ağından açılamadı.

## Kaynaklar
1. AOL Games, "Empires & Allies World Domination: Everything you need to know", 18.02.2012:
   https://www.aol.com/2012/02/18/empires-allies-world-domination/
2. "Get Ready for World Domination in Empires and Allies", 02.2012:
   https://thegametech.blogspot.com/2012/02/get-ready-for-world-domination-in.html
3. AOL Games, Empires & Allies Leaderboards, 03.08.2011:
   https://www.aol.com/news/2011-08-03-empires-allies-leaderboards.html
4. Önceliklendirme ve dikey dilim: https://hacknplan.com/blog/prioritizing-features-in-game-development ,
   https://hacknplan.com/blog/understanding-vertical-slicing , https://generalistprogrammer.com/tutorials/how-to-scope-an-indie-game
