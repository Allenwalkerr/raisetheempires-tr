# Devir: son durum ve sıradaki işler

## 00. Son durum (24 Kasım 2026, PR #58'e kadar ve yol haritası) — önce bunu oku

Aşağıdaki bölümler tarih sırasıyla eski notlardır; bu bölüm onları günceller.

**12 Kasım'dan sonra birleşenler:**
- PR #55: devir notu.
- PR #56: yeni oyun sayfası (`templates/oyun_cerceve.html`, `sunucu/oyun_sayfasi.py`). Yalnızca oyunun kendi
  resimleri; arkada oyunun sahne duvarı; başlıkta seviye ve XP çubuğu.
- PR #57: birlik adları ve hedef etiketleri (`test/birim_adlari_test.py`); giriş testlerinde saat sabitlendi
  (`login_clock`).
- PR #58: çeviri denetimi, yaklaşık 340 düzeltme.

**Yol haritası (`docs/YOL-HARITASI.md`):** ölçüme dayalı öncelik sırası; sayıları
`docs/denetim/hesap/yol-haritasi/olcum.py` üretir; bağımsız denetimden geçti. Sıradaki işler, sırayla:
1. Kaydı dosya olarak indir ve başka bilgisayarda yükle: **yapıldı** (`kayit-indir-yukle` dalı). Kaydın tamamı taşınır
   (yedeklerin tutmadığı avatar ve Titan savaşı da). Dosyaya girmeyenler: yedekler ve bütün kayıtların ortak kullandığı
   dosyalar (`bot_empires.json`, `event_buildings.json`: bot işgalleri ve süren etkinlik öbür bilgisayarınkidir).
   İki sunucuyla tarayıcıda ve Ruffle'da denendi (85. seviye kayıt); Windows'ta, eski Chromium 82'de denenmedi.
   Yüklemeden önceki yedek kaydın tamamını tutar (`whole_save`); öbür yedekler eskisi gibi avatarı ve Titan savaşını
   tutmaz. "Daha yeni sürüm" uyarısı `version` yazısına bakar; o yazı yükseltilmedikçe yeni sürümün kaydı ayırt edilmez.
   Aynı dalda giriş, yeni imparatorluk ve kayıt düzenleyici sayfaları oyun sayfasının görünümüne geçti
   (`templates/sayfa.html`, `css/sayfa.css`); resimlerin hepsi oyunun SWF'lerinden (`img/oyun/kaynaklar.json`).
   Bilinen sınırlar: yüklemeden **önceki** sıradan bir yedek geri getirilirse avatar ve Titan savaşı yüklenen dosyanınki
   kalır; elle eksiltilmiş bir dosya (`expansions`, `energy` yok) yüklenir ama girişte açılmaz, öbür kayıtlar etkilenmez.
   Komşular, ana sayfa ve değişiklikler sayfaları da öyle; eski Facebook görünümünde sayfa kalmadı.
2. Liderlik tablosu: **yapıldı** (`sunucu/leaderboards.py`, varsayılan açık, `--no-leaderboards` kapatır). Kupa düğmesi
   oyunun kendi tablolarını açar; oyuncu, bu bilgisayardaki öbür kayıtlar ve oyunun müttefikleri sıralanır.
   - Puan istemcinin saydığı olaylardan sayılır (`LeaderboardManager`): yok edilen birim, kritik vuruş, güç, XP, siyah
     kalp, Element Z ve altın harcaması, ustalık, komşu savunması; sefer ve dalga tabloları kayıttan. Eski kayıtlar
     sefer dışında 0'dan başlar.
   - Bilinen sınır: birliğin Element Z ile saldırısı (PT birimleri) ve Mech Lab harcaması sunucuda düşülmüyor (eski
     eksik), Element Z tablosunda da sayılmıyor; pencere açılınca o puanlar geri gider.
   - **Bizim kuralımız (oyunda ne olduğu bilinmiyor):** müttefiklerin puanı seviyelerine göre sabittir, en yüksek
     seviyede altın ödülün %60-100'ü. Müttefikler oynamaz, puanları değişmez.
   - Pencerede 9 sekme var (`LeaderboardScreen.tabs`), oynanabilir tablo 12: her pazartesi (UTC) üç tablo dinlenir,
     puanları saymaya devam eder. Hâkimiyet tablosu kapalı: sunucu o puanı tutmuyor.
   - Tabloların bitişi veride 2032: haftalık sıfırlanma yok, her ödül bir kez alınır.
   - Ruffle'da sekmeler, puanlar, ödül alma ve yeniden açılış denendi (85. seviye kayıt); gerçek Flash'ta denenmedi.
   - İstemci yaması: oyuncu kendi komşusu olarak da geldiği için ikinci, 0 puanlı satırı çıkıyordu (`client_patches.py`).
3. Bot akınları: **yapıldı** (`sunucu/bot_raids.py`, `sunucu/occupation.py`; varsayılan kapalı, `--botraids` ya da
   `[Features] botraids = true`). Girişte, son akından en az 4 saat sonra (`[Raids] hours`, en az 1), bir bot adada
   5x5 karelik yer işgal eder; oyunun kendi bayrağı, penceresi ve savaşıyla püskürtülür.
   - Oyunun verisinden: en az 8. seviye (`GlobalPVPMinLevel`), seviyeye göre en çok 1-3 işgal (`pvpOccupationLimits`),
     süre 2 gün (`GlobalPVPInvasionDuration`), iki kat enerji (`PVPActionPenaltyEnergyMult`), ödül `manualDefend`
     (İvmelenme Merkezi çalışırken x3, MI6 ile +1). Kalkan ve küresel PvP'den çıkma akını önler, çalışan kule çevresini korur.
   - **Bizim kuralımız:** akının girişte ve 4 saatte bir gelmesi (`PVPPillageCooldown` süresi) ve bir binaya inmesi.
   - İstemcide kurbandan kaynak alan bir kural bulunmadı, bu yüzden akın oyuncudan bir şey almaz.
   - Bayraktan bağımsız üç düzeltme (ikinci bir yerel kaydın işgalinde de geçerli): işgalde iki kat enerji, püskürtme
     ödülü ve yardımcı ekibi dolunca işgalin kalkması kayda yazılıyor; önceden yalnızca ekranda oluyordu.
   - Ruffle'da denendi (85. seviye kayıt): bayrak, botun adı ve resmi, savaş, zafer penceresi, enerji ve ödül ekranda ve
     kayıtta aynı. Ekip toplayarak püskürtme, süre bitimi ve kule yalnızca testle; gerçek Flash'ta denenmedi.
4. "Sen yokken" özeti.
5. Bayram takvimi ve oyunun kendi Türk birlikleri.
6. Dünya Hakimiyeti.
Her iş için önce tasarım notu (yol haritası 5. bölüm).

**Depo olayı (Kasım 2026):** depo GitHub'da silindi, sonra geri getirildi; kullanıcı GitHub adını değiştirdi.
Güncel adres: `Allenwalkerr/raisetheempires-tr` (eski adres `lahmacunveayran/...` açılmıyor).
Yeni bir oturum depoya ulaşamazsa: deponun güncel adresi kullanıcıdan alınır, Claude GitHub uygulamasının izni
yeniden verilir (github.com/apps/claude).

**Gönderilmemiş dallar (26 Aralık 2026):** yol haritası GitHub'a hiç gitmemişti; oturum kaydından yeniden kuruldu.
Üç eski dal (`arsiv/kayit-mutant`, `arsiv/savas-mutant`, `arsiv/megaseries-guncel`) yalnızca kullanıcıya verilen
`devir.bundle` dosyasında. Oradaki mutant dallarının test değişikliklerinin çoğu `main`'de; ölçüm raporları
karşılaştırılmadı.

**Kullanıcıda denenecek (bulutta yapılamaz):** kayıt yedeği (`TurkceOyun\yedekle.py`), son sürümle kurulum,
oyunda çeviri ve birlik adları, yeni oyun sayfasının eski Flash tarayıcısında (Chromium 82) akıcılığı, saate bağlı
özellikler.

**Kardeş depo:** socialempires-tr için aynı yol haritası çalışmasının istemi kullanıcıya dosya olarak verildi.

## 01. Durum (12 Kasım 2026, PR #54'e kadar)

Aşağıdaki bölümler tarih sırasıyla eski notlardır; bu bölüm onları günceller. Bir maddenin "açık" görünüp burada yapıldı
denmesi, burada yazanın geçerli olduğu anlamına gelir.

**Bu oturumda birleşenler:** yol bedeli (PR #20), Elçilik kalkanı (PR #21), ziyaretçi hızlandırması %20 (PR #22),
işgale karşı mürettebat alımı (PR #23), pazara birim koyma (PR #24), üretim süresini kısaltan araştırmalar (PR #18),
belgeler (PR #25), geçiş yedeği ve dosya yazımları (PR #26), kayıt silme ve geri getirme (PR #27), belge (PR #28),
başka kayda yazımda kilit (YC-03, PR #29), savaş testlerinin kalan boşlukları (SAV-08, PR #30), komando bonusu ve
Ödül Merkezi soğuması (PR #31), seferlerin açıklama çevirisi (PR #33), Dünya Oyunları (PR #34), Savunma Kulesi
(PR #35), Birim Fabrikası (PR #36), dünya işlemlerinin parametre listesi (PR #37), Mahalle (PR #38), birim depoları
(PR #39), testlerde komşu seviyesinin geri konması (PR #40). Sonra: devir notu (PR #41), bulutta Ruffle ile oyun sınama düzeneği ve
sonuçları (PR #42, #43; `turkce/araclar/emulator/`, sonuçlar `DENENECEKLER.md`), savaşta saldırı enerjisinin sunucuda
da düşmesi (PR #44: önceden yalnızca istemcide düşüyor, F5 geri veriyordu; emülatörde bulundu).

**PR #45–#54 (12 Kasım 2026):**
- Emülatör: bina yerleştir + F5 (PR #45). Satılan binanın F5'ten sonra geri gelmesi düzeldi: satışta nesne kimlik ve
  konumla birlikte eşleşiyor (PR #46, emülatörde bulundu).
- Kontrat kilidi listeye bir kez giriyor (PR #47). Dünya Oyunları erken kapanmıyor; CI özet adımı sabitlendi (PR #48).
- "Yalnızca istemcide değişen kaynak" taraması: nakitli araştırma/kontrat (PR #49), Hayatta Kalma "devam" nakdi (PR #52)
  artık sunucuda da düşüyor. Kara Borsa takası, PvP müttefik canlandırma (PR #51), savaş kaybını geri alma ve birim
  diriltme (PR #53) de yazıldı ama bugün oyunda kapalı (sunucunun göndermediği deneylere bağlı). Kaçış fidyesi
  bilerek düzeltilmedi: tutarı istemcinin rastgele sayısından geliyor, sunucuda doğrulanamıyor.
- Kurulum: tek `empires-setup.exe` Türkçe yamayı kurup açıyor; kapalı özellikler `RaiseTheEmpires.ini [Features]`
  ile açılıyor (PR #50).
- Depo ve sürüm düzeni (PR #54): kökte yalnızca `empires-server.py`; diğer sunucu modülleri `sunucu/` altında.
  Releases sayfasında tek sürüm: her `main` birleşmesinde `vYYYY.AA.GG.N` yayınlanıyor, eskiler siliniyor. İlk sürüm
  `v2026.11.12.14` yayınlandı ve doğrulandı (tek sürüm, tek etiket, `empires-setup.exe` ekli).
- Kullanıcıda denenecek: kayıt yedeği (`TurkceOyun\yedekle.py`), sonra yeni sürümle kurulum/güncelleme; Windows'ta
  kurulum ve saate bağlı özellikler (fabrika süresi, Meclis saldırısı bitişi, Dünya Oyunları) bulutta denenemedi.

**Emülatör (bulutta, 85. seviye kayıt):** giriş, Kuzgun Saldırısı, Mahalle (ev ekle, hasat, 2. blok), depo (koy, çıkar),
savunma kulesi, fabrika penceresi, Elçilik kalkanı, savaş ve müttefik, birim/bina/arazi alıp F5 geçti; 15 dk açık
tutmada hata ve çökme yok. Ruffle'ın saat hatası yüzünden saate bağlı olanlar (fabrika süresi, Meclis saldırısının
bitişi, Dünya Oyunları) bulutta denenemiyor: kullanıcının oyununda denenmeli. Aşağıdaki "Yeni" bölümlerinin hepsi artık `main`'de.

**Birleşti: Dünya Oyunları, varsayılan kapalı.** `world_games.py`,
`--worldgames` ile açılır (`python empires-server.py --worldgames`); bayrak kapalıyken kayıtlar değişmez (testle
sabit). Açıkken, 15. seviyeden bir oyuncu girince: deney `empire_battlegames_master`=3 verilir, adaya stadyum (WGS1)
konur (suyun üstüne, istemci kendisi koymuyor), girişteki cevaba `DATE_RANGE_OVERRIDES` ile oyuncuya özel 19 günlük tarih
aralığı eklenir (istemci günün görevini buradan hesaplıyor: 1. gün QWG001 ... 17. gün QWG017), yalnızca günün görevi
başlatılır, eski günlerin bitmemiş görevleri kapanır. Madalya (WGM) görev ödülü. Pencerede 5 madalya = 1 birim
(`ExchangeWorldGamesRewards`); 19. günden sonra stadyuma tıklayınca `GiftBuilding`: istemci kendi başına 5'er madalyayı
sırayla Bull Tank, Varun, Horten'e çeviriyor, sunucu da aynısını yapıyor; en az bir madalya kazanana kupa (WGS2)
envantere girer, stadyum kalkar. Oyuncu yokken bittiyse giriş bunu kendisi yapar.
Oyunda denenecekler (hiçbiri denenmedi):
- İlk giriş: stadyum suyun üstünde belirdi mi (su yeri bulunamazsa konmaz, konsolda "No water spot" yazar), tıklayınca
  pencere açılıyor mu, görev günü doğru mu.
- `PU_WorldGamesPopup.swf` (değişim sonrası "Tebrikler" penceresi) dosyası yok ve yerine koyacak uygun dosya yok.
  Bu yüzden değişimde sunucu birimi ve madalyayı kaydediyor ama cevaba `item` koymuyor: oyunda madalya 5 azalır,
  birim **F5'ten sonra** görünür. (Dosya olsaydı istemci kendisi ekleyip pencereyi açardı; dosya eklenince sunucu
  otomatik `item` gönderir.) Pencere donarsa F5 yeter, kayıt doğru.
- `PU_WorldGamesFinalDialog.swf` (son 2 gün ve 17. görev bitince açılan pencere) yok; yerine ana pencere
  (`PU_WorldGamesMain.swf`) gönderiliyor (`ASSET_STAND_INS`). İstemcinin o durumdaki kodu ana pencerenin alanlarını
  kullanıyor; yine de denenmeli. Son penceredeki "Tamam" düğmesi yok: kupa için bitiş gününden sonra stadyuma tıkla.
- Gün değişimi yalnızca girişte olur: gece yarısından sonra yeni günün görevi için sayfayı yenile.
- Kupanın kuralı (en az bir madalya kazanma) istemcide görünmüyor, tahmin; 5'ten az artan madalyalar envanterde kalır.

**Birleşti: Sınırlı Sürüm Birim Fabrikası, varsayılan kapalı.** `le_factory.py`,
`--lefactory` ile açılır; bayrak kapalıyken kayıtlar değişmez (testle sabit). Açıkken girişte deney
`empire_le_factory`=3 verilir (LEF1 mağazada görünür) ve oyuncuya `lufCodes` / `lufZRTData` / `lufEndDate` /
`lufCodesLevelUnlocked` gönderilir. **Haftalık liste Zynga'nın asıl verisi DEĞİL, bizim kuralımızdır** (asıl liste
Zynga sunucusundaydı, hiçbir dosyada yok; kullanıcı kendi kuralımızı onayladı). Kural: hafta = unix zamanı // 7 gün;
havuz = adı `LE_` ile başlayan, Titan/mega/villain/silah olmayan, satın alınabilir, ikon ve harita resmi `assets/`
altında bulunan ordu/hava/deniz birimleri (şu an 297, koda göre sıralı); `random.Random(hafta)` ile 4 birim, her biri
için L034..L041'den 4 farklı parça (sıra = partIndex 0..3), parça sayısı = `randint(2, 4) + min(4, gereken_seviye // 15)`.
Bitiş = sonraki haftanın başı; `extendTime` (20 nakit, +1 gün; istemci: `LEUnitFactoryManager.extendTime`) aynı hafta
içinde ileri iter, yeni hafta sıfırlar. `unlockLevelGate` birimin nakit bedeli x 4 alır (istemci kendi hesabı).
- **Fabrikadan kurulan birim:** istemci parçaları yalnızca kendi envanterinden siler (`deductParts`) ve nakit almaz;
  sunucuya giden istek (`place`, `isGift` yanlış) kışla, kara borsa ve mağazadan yerleştirmeyle aynı. Sunucu, bu haftanın
  kataloğundaki bir birim, envanterde bütün parçaları tamken yerleştirilirse onu fabrikadan sayar: parçaları düşer, nakit
  almaz (`le_factory.factory_build`). Bilinen sınır: aynı birim, bütün parçaları elde tutulurken mağazadan alınırsa o da
  fabrikadan sayılır.
- Oyunda denenecekler (hiçbiri denenmedi): LEF1 mağazada çıkıyor mu (Store, deney 3), satın alıp yerleştirince
  `LEFactoryUnitSelector.swf` açılıyor mu, 4 birim ve parça sayıları görünüyor mu, saat bitişe doğru sayıyor mu,
  "uzat" düğmesi 20 nakit alıp saati 1 gün uzatıyor mu, parçaları mağazadan alıp birim yapılıyor mu.
**Birleşti: Savunma Kulesi, varsayılan kapalı.** `defense_tower.py`,
`--defensetower` ile açılır; bayrak kapalıyken giriş cevabı ve kayıt değişmez (testle sabit).
- Kule 1 (DT1) ve Kule 2 (DT2) satılmaz; görev ödülüdür: Q130D (10. seviye, deney `empire_defense_tower_feature`=2)
  ve Q130E (25. seviye, `empire_defense_tower_2_feature`=2). Sunucu girişte iki deneyi verir ve bu iki görevi kendisi
  başlatır (genel görev motoru açık görev sayısı 20'yi geçince atlıyordu; `quest_engine.gated_quests`).
- Kule 3 (DT3, "Direct Relief") listedeki altın/odun/nrare1 ile alınmaz: `<directPay>` var, mağazada "x USD" düğmesi
  çıkar ve tıklama `openInAppPurchaseAPI` (gerçek para) çağırır; `templates/js/empires.js`'te bu işlev boştur
  (`Store.addComponent`, `Store.doDirectPayItem`, `PromoManager.onDialogAccept`). Bu yüzden `empire_defense_tower_3_feature`
  deneyi verilmez, kule 3 mağazada görünmez.
- Çalıştırma: kuleye tıklayınca `PU_DefenseTower.swf` açılır (dosya var). "Kullan" envanterdeki bir B48'i alır, "Satın
  al" 5 nakit alır; ikisi de `defenseTimeExtend` adımını `{buy: 1|0}` ile gönderir. Sunucu dünya nesnesinde
  `defenseTowerExpTS` (saniye) değerini `max(şimdi, eski) + 8 saat` yapar; yuva sayısı DT1 3, DT2 4. `defenseTimeChanged`
  yalnızca istemcide bir olay adı, kaydedilmez.
- Kulenin işi: istemci, çalışan kulenin çevresindeki alanda işgal yeri seçtirmez (`PVPManager.isValidOccupationLocation`).
  Bu sunucuda adaya kimse saldırmıyor (botlar yalnızca saldırı alır; yerel iki kayıt arasında saldırı hariç), bu
  yüzden oyunda görünen etki: sayaç, görev zinciri (Q130D -> Q0770 -> Q0771 -> Q0227 -> Q0228) ve kulenin görünümü.
  Sunucu tarafında `ERR_CANT_INVADE_AREA_IMMUNE` (108) cevabı yapılmadı.
- Görev işlemleri `countDefenseTowerActive` ve `pvpAttackWithDefenseTowerActive` istemcide yok (ilerlemeyi sunucu
  hesaplıyor); anlamı yalnızca adlarından çıkarıldı: etkin kule sayısı; kule etkinken bir işgal yeri koyma. Doğrulanamadı.
- Oyunda denenecek: Kule 1 görevi geldi mi, kule yapılıp (parçalar) tıklayınca pencere doğru açılıyor mu, B48 kullanınca
  süre ve sayaç F5'ten sonra aynı mı.

**Birleşti: Mahalle (Neighborhood), varsayılan kapalı.** `neighborhood.py`,
`--neighborhood` ile açılır; bayrak kapalıyken giriş cevabı ve kayıt değişmez, dört adım genel yoldan geçer (testle sabit).
Her iddia istemci bayt kodundan: ayrıntı `neighborhood.py` başındaki açıklamada.
- Bina BB24 (75000 altın, 18. seviye, deney `empire_neighborhood_master`=3). Giriş deneyi verir; 18. seviyede QNBHD0
  (BB24 verir) -> QNBHD1 (yerleştir, 20. duruma gel) -> QNBHD2 -> QNBHD3 zinciri çalışır. QNBHD2'nin iki işlemi
  (`neighborhoodHouses` 4, `blockUnlocked` 1) istemcide yok; sunucu hesaplar: binadaki ev sayısı ve 1. bloğun 5. yeri
  (metinlerden çıkarıldı, doğrulanamadı).
- Dört adım (`performAction`, üçüncü parametre liste): `NeighborhoodInfo` [{id}], `addItem` [ev, {block}], `removeItem`
  [ev, {block}], `harvest` [[ev numaraları]]. Ev adaya geri yerleştirilene kadar yalnızca binanın `blocks.blockN`
  listesinde durur (adadan kalkar, nüfusa yine sayılır: `lookup_yield`). Cevap her adımda binanın bütün nesnesi + `harvest_info`
  + `crewInfo` + `slot_unlocked`.
- Toplama: evin kendi durum makinesi (9 hazır -> 10 öder: altın `$CollectingTaxesCoins`, enerji -1, xp 1 -> 8 olgunlaşma).
  Enerji yetmezse (istemci gibi) hiçbir şey olmaz. 5 evli blok, o bloğun altınının %5 / %7 / %10'unu (tam sayıya
  kırpılır) ek verir.
- Mürettebat: genel `staffPosition` adımı yer ekler; Mahalle için sunucu artık yer başına 3 nakit alır (istemci
  `CrewManager.buyCrewSlot` ile yerelde alıyor, F5'te geri geliyordu). 3 yer dolunca 1. bloğun 5. yeri açılır
  (`slot_unlocked`; kuralı istemci hesaplamıyor, metinlerden çıkarıldı, doğrulanamadı). `crewRequest` artık
  `numUnbuyableSlots` olmayan şablonda (neighborhood) KeyError vermiyor.
- Aşamalar: 20 / 21 / 22. durum = 1 / 2 / 3 blok. Aşamadan çıkarken `parts_building.remove_parts` aşamanın `partsFrom`
  eşyasının (BB25 / BB26) parçalarını alır.
- **Eksik dosya:** `PU_NeighborhoodParts.swf` (2. ve 3. blok "Unlock" penceresi, BB25/BB26 `buildingPartsDialog`) yok.
  `ASSET_STAND_INS` onun yerine `WeaponCenter_PartsGather.swf` gönderir (başka binanın resmi; istemcinin okuduğu bütün
  alan adları o dosyada var, bkz. `neighborhood.py` başı). Oyunda denenecek: "Unlock" penceresi açılıyor mu, parçalar
  doğru sayıda, "Finish" 2. bloğu açıyor mu (21. durum), parçalar envanterden düşüyor mu.
- Oyunda denenecekler (hiçbiri denenmedi): mağazada Mahalle çıkıyor mu (18. seviye, deney 3), yerleştirip bitince
  tıklayınca `PU_Neighborhood.swf` açılıyor mu, ev ekle/çıkar, "Harvest" ve enerji, 3 mürettebat yeri alınca 5. yer,
  F5'ten sonra evler ve nüfus aynı mı. Çıkışta enerji/altın aynı mı.
- Bu iş sırasında bulunan parametre hatası (`defense_tower`, `world_games`, `le_factory`, `mayhem` üçüncü
  parametreyi nesne sanıyordu) PR #37 ile düzeltildi (`first_param`).
**Birleşti: Birim depoları (hava WHS1, deniz WHN1, kara WHA1), varsayılan kapalı.**
`warehouses.py`, `--warehouses` ile açılır; bayrak kapalıyken giriş, `setState` ve `add` / `placeFromWarehouse` adımları
değişmez (testle sabit). Her kanıt `warehouses.py` başındaki açıklamada (sınıf.metot + bayt kodu konumu) yazılı.
- Girişte üç deney (`empire_depot_{air,navy,army}_master`=3) verilir (depolar mağazada görünür: 23. seviye, 50000 altın,
  5000 odun, 50 nadir) ve 23. seviyede Q120J / Q120K / Q120L (ödül: depo) sunucu tarafından başlatılır. Depo, istemcide
  ilk depo kurulunca kendiliğinden açılır (`WarehouseExperimentManager.registerWarehouse`).
- Depo nesnesinde istemcinin okuduğu alanlar: `items` ({birim kodu: sayı}), `tier` (yoksa 1), `limit` (istemci okuyup
  kademe kapasitesiyle ezer: `WarehouseComponent.<init>`). Kapasite = XML `warehouseTiers[tier-1]` (hava 2, 8, 16 ...;
  kara 4, 8, 16 ...). Depo yalnızca kendi türündeki birimi alır; yapılmış (durum >= 14) olmalı.
- `add` adımı pazarın da adımıdır; hedef nesne depo ise depo işler (`warehouses.handles`), pazar eskisi gibi. Üçüncü
  parametre `[{item, itemid, facid, source}]`. Kaynak: adadaki birim (`itemid` = nesne no, sunucu nesneyi siler; istemci
  silme/sat göndermez), envanter (source 2, 1 adet düşer), mağaza (source 1, `place` ile aynı: yalnızca nakit bedel),
  bina (source 3: kışla/tersane/hangar; istemci `setState` göndermez, sunucu tıklamayı kendisi yapar; LE fabrikasında
  parçaları düşer), başka depo (`facid`). Depodan çıkarma: `placeFromWarehouse`, hedef yeni birimin kaydı (id 0),
  sunucu bir sonraki nesne no'yu verir (`globalObjectId`, `place` gibi).
- Kademe yükseltme: pencere parça toplar (`WarehouseUpgradePartsGather`), sonra `setState` (referenceItem = XAD1 vb.
  `warehouseUpgrades[tier-1]`) gelir; sunucu parçaları düşer ve `tier` + 1 yapar. Son kademede (11) bir şey yapmaz.
- Filolar ve savaş: sunucu bu kodlara dokunmaz. Filo kurunca istemci deponun birimini yalnızca "tutulu" sayar
  (`WarehouseUnitManager.holdUnit`), depodan silmez; bu sunucu girişte filo vermediği için yeniden yüklemede tutulan
  birim kalmaz, çoğalma ya da kayıp olmaz. Savaşta ölen depo birimi yalnızca istemcide düşer (`Fleet.removeUnitObject`);
  sunucu adadaki birimlerin kaybını da kaydetmiyor, yani F5'te geri gelir (var olan kural). Doğrulandı: yalnızca
  bayt kodundan; oyunda denenmedi.
- Görevler: QB124/QB130/QB134 `countUnitsPlacedInDepot`, QB126/QB132/QB136 `countDepotsUpgraded` istemcide yok; anlamı
  yalnızca adlarından çıkarıldı (depodaki birim sayısı; kademesi en az `warehouseMinTier` olan depo sayısı). Doğrulanamadı.
- Bilinen sınırlar: depo satışını sunucu kontrol etmiyor (istemci içinde birim olan depoyu satmaya izin vermiyor,
  `GMSell.canSellHighlightedObject`); mağazadan nakitsiz birimde istemci kaynak ve deneyim keser, sunucu (`place` gibi)
  kesmez; depoya giden birim `place` adımı göndermediği için "birim yerleştir" görevleri o birimi saymaz.
- Bağımsız incelemeden sonra: binadan (kaynak 3) birim yalnızca binanın `referenceItem`'ı o birimse gelir (boş ya da
  başka birim yapan kışla birim vermez); LE fabrikasından yalnızca parçalar envanterdeyse. Kışlanın "hazır" durumda
  olduğunu ayrıca kontrol etmiyor (istemci yalnızca hazır birimi sürükletiyor).
- Bayrak kapalıyken de Q120J/K/L kendiliğinden başlamaz (modül yüklenince kilitlenir, savunma kulesi ve dünya
  oyunları gibi): kayıtta depo deneyi olsa bile bayraksız işe yaramayacak bir depo verilmez. Bayrakla oynanıp sonra
  bayrak kapatılırsa depolar mağazada kalır, içlerindeki birimlere ulaşılamaz (`add` pazar koduna düşer, istek geri
  alınır, kayıt bozulmaz).
- Oyunda denenecek: depo mağazada çıkıyor mu, kurulunca depo penceresi (`PU_AirDepot_Popup.swf`) açılıyor mu, adadaki
  birimi sürükleyince giriyor mu, F5'te içeride mi, çıkarınca adaya geliyor mu, kışladan bitmiş birim doğrudan depoya
  gidiyor mu (kışla boşalıyor mu), parçayla yükseltme (kapasite büyüyor mu), filo kurunca depodaki birim seçiliyor mu.

**Gerçekten açık kalanlar:**
- Kullanıcının bilgisayarında (bulutta yapılamaz): kaydı yedekle (`TurkceOyun\yedekle.py`), kurulumu son `main`'e
  güncelle, oyunda dene (yol bedeli, kalkan, ziyaretçi hızlandırması, pazar, etkinlikler ve bayraklı özellikler:
  `--mayhem`, `--worldgames`, `--lefactory`, `--defensetower`, `--neighborhood`, `--warehouses`, `--botraids`; her birinin
  denenecekleri yukarıda kendi bölümünde),
  Natlies'e söz verilen kurulum paketi denemesi (`tur3/inceleme/OZET.md`).
- Yapıldı: CEK-07 (silme yalnızca onaylı POST, silinen kayıt kayıt düzenleyiciden geri getiriliyor; PR #27), CEK-12
  (bot/etkinlik/mini seri dosyaları çağrı başarılı olunca yazılıyor; PR #26), CEK-15 (geçiş yedeği kayıt değişmeden
  önce; PR #26).
- Açık kod işi kalmadı (682 test, normal, ters ve karışık sırada geçiyor). YC-02'nin kalanı bilerek değiştirilmedi: kayıt yazılamazsa
  istemci paketi yeniden gönderiyor (`TransactionManager.onAmfBatchFault`), AMF hata zarfı bunu bozardı.
- Doğrulandı, değişiklik gerekmedi: Titan Laboratuvarı'nda kazanınca 3 parça istemcide yalnızca yerel ekleniyor
  (`BattleMechlab.showWonPopup`), sunucu da bir kez ekliyor.
- Karar verildi: parası yetmeyen satın almada sunucu istemci gibi davranıyor (kontrol yok); olduğu gibi kalıyor.
- Yapılacak bir şey yok: CEK-13 (istemcinin kendi eksiği), `/wipe_session` POST ve 500 sayfası (dayanak yok).

## 0. Güncel durum (10 Kasım 2026) — önce bunu oku

Aşağıdaki §1-§6, 6 Kasım'daki durumdur; bu bölüm onu günceller.

- **PR #3** (`denetim-1` → `main`, televizyontamircisi açtı): denetim-1'in bütün işi ve genişleme bedeli düzeltmesi. Otomatik birleştirme açık. 422 test geçiyor (Python 3.14, normal ve ters sıra).
- **PR #4** (`kalkan-ve-genisleme` → `main`, PR #3'ün üstüne kurulu):
  - Savaşta kalkan zamana yayılan hasarı (DoT) da alıyor (`BattleHost.updateUnitHealth`).
  - Genişlemede anahtar yetmezse hiç düşülmüyor (`Player.removeInventoryItem`).
  - Savaş motoru ve PR #46 denetim raporları: `docs/denetim/hesap/test-kalitesi/tur3/`.
  - 424 test geçiyor.
- **§3.1 savaş motoru denetimi: yapıldı.** Bağımsız denetimde tek gerçek fark DoT ile kalkan çıktı, düzeltildi (PR #4). Kalan küçük farklar `tur3/savas-denetim/OZET.md`'de; gerçek kayıtlarda oluşmuyorlar.
- **§3.2 upstream PR #46: Natlies'in 4 yorumu da yanıtlandı.**
  - Önceki 3 yorum yapılmıştı. Ek olarak:
    - 114c86b: backups.db kurulumu ilk seferde başarısız olursa yeniden deneniyor.
    - ae82978: MySQL için LONGBLOB ve Double sütunları.
  - 4. yorum (pickle güvenliği): 9ca6259. Yedekler msgspec ile saklanıyor; eski pickle yedekleri yalnızca set, frozenset ve BattleContext'e izin veren bir Unpickler ile okunuyor.
  - #47'nin dalı (`megaseries`) güncel #46 ile birleştirildi.
  - Natlies'e "kurulum paketini de deneyeceğim" dendi: **kullanıcı Windows'ta deneyecek.** Adımlar `tur3/inceleme/OZET.md`'de.
- **§3.3 genişleme bedeli: yapıldı** (PR #3 ve PR #4).
- **Açık:**
  - §3.3'teki diğer maddeler:
    - **Pazara birim koyma:** yapıldı (PR #24). Ayrıntı:
      - İstemcide iki tür var: `resource` ve `buildable`.
      - Bir `buildable` sipariş, önce adadaki boştaki birimleri dünya nesnesinin `unit` alanında 2 (`UNIT_IN_MARKET`) olarak kilitliyor, kalanı envanterden alıyor (`MarketHost.removeInventoryItem` / `updateWorldUnits`).
      - Filodaki birimler de istemcide kilitli sayılıyor, ama bu kayıttan değil filo listesinden birim koduna göre kuruluyor (`Fleet.modifyUnitInventory`). Sunucu yanlış birimi seçerse F5'ten sonra karışabilir.
      - Çevrimdışı satış yok (`TMarketBuy` yalnızca ziyaretçinin akışı). Pazar yalnızca park yeri; fayda düşük, risk yüksek.
      - **Yapıldı (PR #24):** `add` önce adadaki boştaki birimleri (`data.unit` yok) `data.unit = 2` yapıyor, kalanı envanterden düşüyor (yalnızca yetiyorsa, istemci gibi); `remove` önce pazarda tutulan ada birimlerini bırakıyor, kalanı envantere ekliyor. İstemci F5'ten sonra kilidi yalnızca `data.unit`'ten kuruyor (`WorldUnitComponent.<init>` / `onAdd`).
      - Bilinen sınır: aynı oturumda filoya adadan birim alınıp (`Fleet.modifyUnitInventory`, kaydedilmiyor) sonra pazara birim konursa, envanter/ada bölüşümü istemcidekinden biraz farklı olabilir; toplam aynı. Oyunda denenmeli.
    - **Parası yetmeyen satın alma:** olduğu gibi kalıyor (istemci de kontrol etmiyor).
  - Mega dizilerin `maxPlays`'i: istemci uygulamıyor (yalnızca mini dizilerde `QuestTree.validForRestarting`), yapılacak bir şey yok.
  - Etkinliklerin çoğu oyunda bir kez denenmeli (`tur3/etkinlik/OZET.md`).
  - §3.4 (kullanıcının bilgisayarında).
  - Upstream PR #46 için verilen söz: kurulum paketi Windows'ta denenecek.
- **Ölçüm işi bitti (11 Kasım):**
  - savaş: 48 bozma sınıflandırıldı, 4 test (PR #8);
  - ödül: 17 bozma, gerçek boşluk yok (PR #5);
  - kayıt: 148 bozma yeniden ölçüldü, 3 test (PR #9).
- **Etkinlik günü:** sunucu artık UTC'ye göre sayıyor, istemci gibi (PR #7).
- **Para işleyicileri denetimi** (13 çağrı + yollar, istemciyle karşılaştırıldı):
  - PR #20: yeni yol parçası 20 altın düşüyor (`RoadTileSetManager.addSegmentHelper` -> `TRoadBuy(liste, adet > 0)` + `Player.buyItem(Road)`, adet 1). Temizleme (`adet 0`), taşıma ve satış bedava. Önceden yol bedavaydı, F5'te altın geri geliyordu.
  - Uyuşanlar: buyFullHeal, multiHarvest, unitUnlock, purchaseUnlock, unlockResource, spend, buyQuestRestartTask, removeExpiredInventory, purchaseContractUnlock, purchaseEnergyRefill.
  - Kapalı deneylerle gelmeyenler: buyRewardItem (`empire_quest_reward_buy`), upgradeResearchBuilding (çağıranı yok), reviveUnits, buyBack, buyUnlimitedEnergy.
  - Savaşta kendi gücünü kullanmak (N83 dahil) envanterden 1 düşüyor: istemcide `Fleet.useConsumable` -> `Player.removeInventoryItem`, sunucuda `quest_engine.progress_useGeneral_consumable` (zaten vardı; ikinci kez düşürmeyin).
  - PR #21: Elçilik kalkanı (`pvp_immunity.py`). `immunityStart` kalkanı kaydediyor (`pvp.immunity = {expTS: şimdi + 18s, hIDs: [uid]}`), `immunityExtend` 3 nakit düşüp `"-1"` ekliyor (`PVPManager.startImmunity` / `extendImmunity`). Önceden ikisi de boştu: F5'te kalkan kayboluyor, nakit geri geliyordu. Bina Q1093 (7. seviye) ile geliyor. Süresi dolunca sıradakine geçişi (`updateImmunity`) istemci yapıyor; sunucu bunu taklit etmiyor (çevrimdışıyken dolarsa yeni süre girişten sayılır, oyuncu lehine küçük fark).
  - Boş cevap alan diğer 7 satın alma (energizerSetup, purchaseAmmoRefill, buyMOTDItem, reviveAllies, unitDropSwitchUnit, bookmarksDailySpin) sunucunun açmadığı deneylere ya da göndermediği verilere bağlı, oyunda gelmiyor. `buyCrewRepelPosition` yalnızca başka bir yerel kayıt adanı işgal ederse gelir; PR #23 ile yapıldı: 1 nakit (`PVPFriendAssist` için `crewCostTemplate` yok, `getCrewTemplateCost` varsayılanı) ve `pvp.invaders["u"+uid].hIDs` içindeki ilk boş yuvaya `"-1"`. İstemci tıklanan yuvayı gönderiyor ama sunucuya sırası gelmiyor; sayı aynı, yalnızca yuvanın yeri farklı olabilir.
- **13 Kasım:**
  - PR #16: bina satışı altın veriyor (`GameItem.sellPrice`), hızlandırma nakit alıyor (`SpeedupItem.cash`: işin `speedUp` eşyası varsa geçen süre payına göre, yoksa `<speedups>` tablosundan kalan süreye göre). Süre kısaltan araştırmalar (`WorldUpgradeManager.getModifiedDuration`) PR #18 ile hesaba katılıyor.
  - Sunucudaki eski "TODO" notları tarandı: savaşta güç satın alma, enerji doldurmada envanter ve mürettebat vergisi gerçek bir eksik değil (ayrıntı commit mesajında).
  - PR #13: CI'da sürüm işi dal başına sırayla çalışıyor. Art arda birleştirilen PR'ların derlemeleri aynı nightly sürümünü silip yeniden oluşturuyordu; biri diğerinin yüklediğini silince HTTP 404 oluyordu.
  - PR #14: parçalı bina nakitle bitirilince (`finishBuildable`) bitmiş kalıyor.
  - PR #15: parçalar normal yoldan bitirilince envanterden düşülüyor (`parts_building.py`, `PartsBuildingItem.getPartCountForIndex`).
  - Sunucunun tanımadığı 20 dünya adımı incelendi.
    - 18'i sunucunun açmadığı deneylere bağlı, oyunda gelmiyor: çekiliş, Dünya Oyunları, savunma kulesi, depolar, sınırlı birim fabrikası, çiftlik kampı, mahalle, dalış alanı, zamanlı binalar, VR6.
    - `buy` başka oyuncunun pazarı için.
    - `visitorSpeedup` (PR #22): yardım kabulünde `visitorHelpType="speedup"` olan ve süresi dolmamış işler (ev, tarla, sözleşme, araştırma, belediye…) artık bitirilmiyor; istemcinin ardından gönderdiği `visitorSpeedup` başlangıcı sürenin %20'si kadar geri çekiyor (`BehaviorState.performSpeedup`, `ServerTimeProgressionHelper.setProgress`). Önceden adım üçüncü parametre nesne olduğu için hataya düşüyordu. Yalnızca iki yerel kayıt arasında ziyaretle gelir.
    - Not: `click_next_state(False, …)` (tıklamasız) süresi dolmamış işte `lastUpdated`'ı şimdiye çekiyor; zamanlayıcıyı sıfırlar. Yalnızca `speedUp` yolunda kullanılıyor (orada doğru), başka yerde kullanmayın.
    - Bir deney açılırsa kaydedilmesi gereken alanlar: savunma kulesi `defenseTowerExpTS`, LE fabrikası `lufEndDate` / `lufCodesLevelUnlocked`.
  - `upgradeBycyber` (Cyber/Amity süs yapıları): hava deposu (WHA1) deneyle kapalı, gelmiyor.
- **12 Kasım:**
  - PR #10: mana eşyası ve mana satın alma kaydediliyor. Mana tavanı `PlayerMana.updateCap` ile aynı.
  - PR #11: Kuzgun Saldırısı (`mayhem.py`). Varsayılan kapalı, `--mayhem` ile açılıyor. Oyunda denenmeli.
  - PR #12: etkinliklerin gün sınırı testleri. İstemci pencereyi `başlangıç <= şimdi < bitiş` olarak alıyor (UTC).
- **11 Kasım:**
  - PR #5 birleşti: Ödül Merkezi komşu savaşlarında da tahvil veriyor; etkinlik denetimi raporu `tur3/etkinlik/OZET.md`.
  - `bos-cagrilar` dalı:
    - görev adımı parayla tamamlanınca nakit düşüyor;
    - komşu savunma çağrıları artık düşmüyor;
    - Hazine Kasası, Ödül Merkezi ve slot makinesi testlerinde beklenen değerler istemciden alınıyor;
    - boş cevap alan para/eşya çağrılarının incelemesi: `tur3/etkinlik/BOS-CAGRILAR.md`. Çoğu, sunucunun ayarlamadığı deneylerle kapalı.
- **Kurallar:** CLAUDE.md'ye "commit'ler kullanıcının adıyla" ve "uydurma yok" kuralları eklendi. GitHub aracı PR açıklamasına kendiliğinden "Generated by Claude Code" satırı ekliyor; PR açınca kullanıcıya söyle.


Bu belge yeni bir oturumun (bulut ya da yerel) işi kaldığı yerden sürdürmesi için yazıldı. Önce [../CLAUDE.md](../CLAUDE.md), [HARITA.md](HARITA.md) ve [SORUN-COZUM.md](SORUN-COZUM.md) okunmalı.

## 1. Dallar

| Dal (GitHub `lahmacunveayran/raisetheempires-tr`) | İçerik | Durum |
|---|---|---|
| `main` | Kullanıcının oyun sürümü. PR #1 ve #2 birleşti. | — |
| `denetim-1` | PR #2'den sonraki bütün test kalitesi işi, sunucu düzeltmeleri, belgeler (aşağıda) | testler geçiyor; **yeni PR açılacak** (PR #2 zaten birleşti) |
| `pr46-yedek-inceleme` | Upstream PR #46'nın dalı `fixes-round-2`, artı bakımcının 3 yorumuna 3 commit (4a6bbbb, 76e315f, b9ccafe) | testleri geçiyor (73); exe denemesi yarım; upstream'e **gönderilmedi** |

Upstream `AcidCaos/raisetheempires`:
- **Birleşenler:** #44 ve #45.
- **Açık:** #46 (yedekler, CSRF, geri alma; bakımcı Natlies'in 3 yorumu var) ve #47 (mini ve mega seriler).
- **Bilgi için:** #49 (xMystico, Ruffle desteği) başka bir katkıcının.

PR #46'nın dalı kullanıcının fork'unda: `lahmacunveayran/raisetheempires`, dal `fixes-round-2`. O fork'a push edilirse PR #46 güncellenir ve Natlies görür.

## 2. `denetim-1`'de ne var (ana dala göre)

1. **Test kalitesi ölçümü ve iki denetim.** Ayrıntı: [denetim/test-kalitesi.md](denetim/test-kalitesi.md).
2. **Sunucu düzeltmeleri:**
   - Titan `<against>` çarpanı.
   - Genişleme anahtarı, enerji eşyası ve enerji doldurma (008865b).
   - `configure_app`.
   - Bozuk bir kayıt (oyuncusu olmayan) artık başka oyuncuların yağma, ziyaret ve yardım çağrılarını düşürmüyor: `get_saves()` onu atlıyor (d676b4b).
3. **Savaş motoru istemciye uyduruldu** (ebc12cc): DoT `<against>`, araştırma hasarı, en az 1 hasar kuralı, CombatChain'in bütün türlere bakması, iyileştirme hedefi.
4. **Yeni test dosyaları:** `server_setup_test.py`, `server_handlers_test.py`, `battle_reward_test.py`, `save_backup_test.py`, `save_migration_test.py`, `save_server_test.py`. Sunucunun kendi çıktısını kopyalayan 8 altın JSON dosyası silindi.
5. **Test yalıtımı:** `server` fixture'ı her testten sonra save.db'yi boşaltıyor (d676b4b). Parçalar birleşince bir testin bıraktığı yarım kayıtlar sonraki testte "başka oyuncu" gibi görünüp 4-5 testi düşürüyordu.
6. **Belgeler:** `CLAUDE.md`, `docs/HARITA.md`, `docs/SORUN-COZUM.md`, bu belge, `docs/denetim/test-kalitesi.md` ve kanıtlar (`docs/denetim/hesap/test-kalitesi/`).

Son doğrulama (6 Kasım, Windows, Python 3.12): bütün test takımı normal, karışık (tohum 7, 42, 3, 99) ve ters sırayla geçti. Sayılar §6'da.

## 3. Yarım kalan işler (öncelik sırasıyla)

### 3.1 Birleşen ama bağımsız denetlenmeyen parçalar (ilk iş)
`denetim-1`'e birleşti ve testleri geçiyor. Ama 2. tur yardımcıları durdurulduğu için bağımsız denetimden geçmedi:
- **Savaş motoru değişiklikleri** (ebc12cc, `battle_engine.py`). Oyunun hesabını değiştiriyor.
  - Bağımsız bir denetçi istemcinin bayt koduyla karşılaştırmalı: `BattleHost.resolveAttack`, `CombatChain.getHitValue`, `UnitItem.getModifier`, DoT tur sonu kodu.
  - Kanıt: `docs/denetim/hesap/test-kalitesi/tur2/savas/`. Oradaki `mut_results.json`'da 66 mutant var: 18 öldü, 46 sağ kaldı, 2 yeniden yazıldı. Ölçüm yarıda kaldı, sağ kalanlar sınıflandırılmadı.
- **Savaş ödülü testleri** (`battle_reward_test.py`). mutmut listesinden 35 mutantın 18'i öldü; kalan 17 sınıflandırılmalı: eşdeğer mi, yalnızca print mi, gerçek boşluk mu. Liste: `tur2/odul/final_full_suite.jsonl`.
- **Kayıt testleri** (`save_*_test.py`). Son commit "YARIM": ortak `server` fixture'ına geçiş yapıldı, testler geçiyor. Kalanlar:
  - denetimin save_engine / save_migration mutantlarının yeniden ölçümü (`tur2/kayit/remut.py`);
  - özet sayılar.

**Yöntem:** her yeni test için fail-to-pass; mutantlar süre sınırlı koşturucuyla (mutmut kullanılmaz). Kurallar: `tur2/ORTAK.md`.

### 3.2 Upstream PR #46: bakımcının yorumları
Natlies'in 3 yorumu (`save_engine.py`):
1. sqlite3 yerine SQLAlchemy kullanılması;
2. `backups.db`'nin `save.db` ile aynı klasörde olması (kaynaktan çalışma, `instance/`, PyInstaller exe);
3. yedek sayısı için komut satırı seçeneği; 85 seviye hilesi elle alınmış yedekleri siliyor.

`pr46-yedek-inceleme` dalında üçü de yapıldı ve testleri var:
- **4a6bbbb:** `backups.db` artık `save.db`'nin yanında; eski yerdeki dosya bir kez taşınıyor, üzerine yazılmıyor.
- **76e315f:** yedekler SQLAlchemy modeliyle tutuluyor (`Backup`, tablo `backups`, aynı sütunlar). Motor bir veritabanı adresinden kuruluyor; eski `backups.db` dosyaları çalışmaya devam ediyor.
- **b9ccafe:** `--max-backups=N` seçeneği (varsayılan 20, 0 = hepsi). Yalnızca otomatik seviye yedekleri siliniyor; bilerek alınanlar hep kalıyor.

**Kalanlar:**
1. Exe denemesi. `tur2/inceleme/exe_check.py` hazır, derleme yarıda kesildi. Exe, kurulu ve taşınabilir düzende çalıştırılıp `save.db` ile `backups.db`'nin nereye yazıldığı gösterilmeli. Ya da PR'a CI'ın eklediği kurulum paketiyle denenmeli.
2. Bağımsız denetim.
3. Kullanıcı onay verince fork'a push (`fixes-round-2`) ve aşağıdaki yanıt.

**Natlies'e yanıt taslağı.** Kullanıcı onay vermeden gönderilmez; commit adları push'tan sonra kontrol edilmeli.

> Thanks for the review, all three points are addressed in the new commits:
>
> **backups.db location** (4a6bbbb): you were right, when running from source save.db is moved into the instance folder but backups.db stayed in MyGamesPath. backups.db now always goes next to the save database that `save_database_path()` picked (source, installed and frozen layouts are covered by tests), and a backups.db left in MyGamesPath by the earlier version is moved once (a copy is kept in backup-save-db, an existing file is never overwritten). I'll also check it with the installer CI attaches to this PR.
>
> **SQLAlchemy** (76e315f): backups are now an SQLAlchemy model (`Backup`, table `backups`, same columns and index as before) on an engine created from a database URL, by default `sqlite:///<folder of save.db>/backups.db`, so a server can point it at another database. Existing backups.db files keep working. I kept it on its own declarative base and engine rather than a Flask-SQLAlchemy bind, so it doesn't depend on how the app is set up; it should be easy to move into your models/alembic setup when that lands — happy to adapt it to whatever structure you prefer.
>
> **Number of backups** (b9ccafe): `--max-backups=N` (default 20, `0` keeps all, documented in SERVERS.md). Backups now record whether they were made automatically (level ups) or on purpose (save editor, cheats, quest commands, seed, deprogress, patches, restores), and only automatic ones are pruned, so the level-85 XP cheat no longer pushes out a backup made before it. Backups from older backups.db files count as made on purpose.

### 3.3 Açık oyun hataları ve kararlar
- **Genişleme satın alınınca bedel alınmıyor:** yapıldı (PR #3, PR #4). Eski not:
  - `GMExpansion.buyExpansion`, önce `Player.buyItem(x01, useCash=false)` çağırıyor.
  - Bedel `ExpansionItem.getAmount(cost, scalar) = cost × scalar^n` (n = açık genişleme sayısı − başlangıç genişlemeleri): 5000 × 1,2^n altın ve 10 × 1,005^n xk01.
  - İşin içinde ayrıca `multiRequirementItemInfo` ve `m_discountInfo` (indirim) var; yuvarlama ve indirim doğrulanmadı.
  - Önerilen kod: `tur2/isleyici/try_fixes.py` → `pay_expansion`. Hata testleri: `tur2/isleyici/zz_server_bugs_test.py`.
- **Parası yetmeyen satın alma (karar: olduğu gibi kalıyor).** Sunucu nakdi eksiye düşürebiliyor. İstemcinin `Player.buyItem`'ı da kontrol etmiyor; pazar arayüzü zaten ödenebilecek olanı gösteriyor. Değiştirmek istemciden farklı davranmak olur. Karar kullanıcının.
- **Pazara birim koymak:** yapıldı (PR #24).
- **`/wipe_session` POST** (denetim mutantı #113): dayanak bulunamadı, açık.
- **500 sayfası** `It went wrong` metnini HTTP 200 ile döndürüyor. İstemcinin hangi durumu beklediği belli değil, değiştirilmedi.
- **Sunucu dosyasında** hiç çalışmayan ~25 fonksiyon var: `tur2/isleyici/cov_with_uncovered.txt`.

### 3.4 Kullanıcının bilgisayarında yapılacaklar (bulutta yapılamaz)
- `denetim-1` için açılan yeni PR birleşince:
  1. yerel `turkce`, `tr/main`'den güncellenir;
  2. oyun çalışma kopyası `TurkceOyun\kod` (dal `oyun`) güncellenir: `git merge turkce`.
- **Bundan önce oyun kaydı yedeklenir:** `TurkceOyun\yedekle.py`. Savaş motoru ve satın alma kodu değişti.
- Oyunda denenecekler:
  - bir savaş (hasarlar makul mü);
  - genişleme anahtarı satın alma (F5'ten sonra envanterde mi);
  - enerji eşyası ve enerji doldurma.

## 4. Bulut oturumu için başlangıç metni

Yeni bulut oturumunu `lahmacunveayran/raisetheempires-tr` deposunda, `denetim-1` dalından başlatıp şu metni verin:

```
Bu depo Raise the Empires'ın Türkçe sunucusu. Önce CLAUDE.md, docs/DEVIR.md, docs/HARITA.md ve docs/SORUN-COZUM.md'yi oku; kurallar CLAUDE.md'de (Türkçe ve basit konuş, commit/PR'a yapay zekâ ibaresi yok, GitHub'a göndermeden önce sor, limitim önemli).

Çalıştığın dal: denetim-1. Sıradaki işler docs/DEVIR.md §3'te, şu sırayla:
1) §3.1: birleşen ama bağımsız denetlenmeyen savaş motoru, savaş ödülü ve kayıt testlerini bağımsız bir denetçiye (sonucu söylemeden, kodu vererek) denetlet; sağ kalan mutantları sınıflandır, gerçek boşluklara fail-to-pass kanıtlı test ekle. Yöntem: docs/denetim/test-kalitesi.md ve docs/denetim/hesap/test-kalitesi/tur2/ORTAK.md.
2) §3.3: genişleme bedeli hatasını istemcinin bayt koduyla (turkce/araclar/abc.py) doğrula ve düzelt; doğrulanamayan ayrıntıyı bana yaz.
3) §3.2: pr46-yedek-inceleme dalını bağımsız denetlet; exe/kurulum denemesinin nasıl yapılacağını bana söyle (Windows exe bulutta çalışmaz).
4) Bütün test takımını normal, ters ve karışık sırayla çalıştır (CI Linux'ta Python 3.14 kullanıyor, onu da kontrol et). Sonra belgeleri (docs/DEVIR.md, docs/denetim/test-kalitesi.md, docs/SORUN-COZUM.md) güncelle.
GitHub'a push, PR açma ve upstream'e (AcidCaos/raisetheempires) yorum yazma için önce bana sor. Upstream'e gidecek Natlies yanıt taslağı docs/DEVIR.md §3.2'de.
```

## 5. Teknik notlar (devralan için)

- **Testi çalıştırma:** depo kökünden `PYTHONPATH=. python -m pytest -q test/`. Linux'ta tek-örnek kilidi sorun çıkarmaz. Windows'ta aynı anda tek pytest çalışır; ayrıntı SORUN-COZUM.md'de.
- **Karışık sıra:** `docs/denetim/hesap/test-kalitesi/denetim2/plugins/denetim2_shuffle.py`. Kullanım: `PYTHONPATH=.:<o klasör> SHUFFLE_SEED=7 python -m pytest -p denetim2_shuffle test/`; ters sıra için `SHUFFLE_SEED=reverse`.
- **İstemci kodu:** `python turkce/araclar/abc.py assets/ZGame.109338.swf method <Sınıf> <metot>`. Daha önce sökülmüş parçalar: `docs/denetim/hesap/test-kalitesi/tur1/abc/` ve `denetim2/bytecode/`.
- **Kanıtlardaki yollar:** `<S>` (geçici klasör) ve `<HOME>` yer tutucudur; betikler çalıştırılmadan önce yollar düzeltilmeli.

## 6. Son doğrulama

`denetim-1`, commit d676b4b, 6 Kasım 2026, Windows, Python 3.12. Linux'ta Python 3.14 ile (CI) henüz denenmedi.

| Koşu | Sonuç |
|---|---|
| normal sıra | 420 geçti, 0 hata |
| karışık sıra (tohum 7, 42, 3, 99) | her birinde 420 geçti, 0 hata |
| ters sıra | 420 geçti, 0 hata |
| fail-to-pass: `get_saves` düzeltmesi geri alınınca | yeni test başarısız (beklenen) |
