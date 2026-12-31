# Emülatörde denenecekler ve plan

Kaynak: `docs/DEVIR.md` içindeki "oyunda denenecek" maddeleri. Ruffle'da denenebilenler; sonuç sütunu denendikçe
doldurulur. "Geçti" yalnızca ekranda görülen ve sunucu kaydında doğrulanan şey için yazılır.

## Liste

| # | Özellik (bayrak) | Denenecek | Nasıl doğrulanır |
|---|---|---|---|
| A1 | Giriş, 85. seviye kayıt | Ada yükleniyor, açılış pencereleri kapanıyor, sunucuda hata yok | Ekran + sunucu günlüğü |
| A2 | Kaydetme | Bir işlem (ör. toplama) sonrası F5: değişiklik duruyor mu | Kayıt veritabanı |
| M1 | Mahalle (`--neighborhood`) | Bitmiş Mahalle'ye tıklayınca `PU_Neighborhood.swf` açılıyor mu | Ekran + `NeighborhoodInfo` isteği |
| M2 | Mahalle | Ev ekle / çıkar; ev adadan kalkıp blokta duruyor mu | `addItem`/`removeItem` + kayıt |
| M3 | Mahalle | "Harvest": altın, xp, enerji | `harvest` + kayıt |
| M4 | Mahalle | 2. blok "Unlock": yedek parça penceresi açılıyor mu | Ekran |
| D1 | Depolar (`--warehouses`) | Bitmiş depoya tıklayınca pencere açılıyor mu | Ekran |
| D2 | Depolar | Adadaki birimi depoya sürükle; F5'te içeride mi | `add` + kayıt |
| D3 | Depolar | Depodan çıkar; adaya bir kez geliyor mu | `placeFromWarehouse` + kayıt |
| K1 | Savunma Kulesi (`--defensetower`) | Kuleye tıklayınca pencere açılıyor mu; B48 ile süre uzuyor mu | `defenseTimeExtend` + kayıt |
| W1 | Dünya Oyunları (`--worldgames`) | Stadyum suya konmuş mu, tıklayınca pencere açılıyor mu | Ekran + kayıt |
| F1 | Birim Fabrikası (`--lefactory`) | LEF1'e tıklayınca seçici açılıyor mu, 4 birim görünüyor mu; "uzat" 20 nakit | `extendTime` + kayıt |
| R1 | Kuzgun Saldırısı (`--mayhem`) | Parlamento durumu ve pencere | Ekran + istekler |
| P1 | Elçilik kalkanı | Kalkan başlat / uzat | `PVPService.immunity*` + kayıt |
| S1 | Savaş | Bir savaş açılıyor, hasarlar makul | Ekran + istekler |

Ruffle'da denenemeyen ya da sonucu kesin olmayanlar: gerçek Flash Player farkları (ör. AMF referansları), ses, kurulum
paketi (Windows), kullanıcının kendi kaydı.

## Plan

1. **Durumu kayda doğrudan kur.** Mağazada gezinmek yerine `kayit_kur.py` ile kaydın bir kopyasına denenecek binayı
   (bitmiş durumda) ve gereken eşyaları ekle. Bina, açılışta kameranın baktığı yere konur ki ekranda görünsün.
2. **Tıkla, resim al, isteği ve kaydı kontrol et.** Her madde için `oyun_ac.js` adımları; ardından sunucu günlüğünde
   beklenen istek (`functionName`, adım adı) ve kayıt veritabanında beklenen değişiklik aranır.
3. **Sıra:** A1 → M1-M3 → D1-D3 → K1 → F1 → W1 → R1 → P1 → M4 → S1 → A2. Limit biterse kalan maddeler burada açık kalır.
4. **Hata çıkarsa:** önce istemci bayt koduyla nedeni bulunur, sonra testle (fail-to-pass) düzeltilir, ayrı PR.

## Sonuçlar

12 Kasım 2026, bulutta Ruffle 0.7.1, `savespack` 85. seviye kayıt, altı bayrak açık, Türkçe mod kurulu
(`turkce/kur.py .`). Binalar `kayit_kur.py` ile bitmiş durumda eklendi.

| # | Sonuç | Kanıt |
|---|---|---|
| A1 | Geçti | Ada Türkçe yükleniyor; sayfa, Flash ve sunucu hatası yok (bütün açılışlarda 0). |
| R1 | Geçti (ilk saldırı) | `startMayhemEvent` + `setBuildingStateGlancingBlow`; Meclis 9 -> 42 (XML `glancingBlow`), `mayhemEvents.DramaStarted`. Yeniden açılışta sahne gelmiyor. Saatin sonu Ruffle'da denenemez (aşağıda). |
| M1 | Geçti | `PU_Neighborhood.swf` yüklendi, pencere Türkçe: 3 blok, 4 yer + mürettebat yeri ("3 ile Al"); `NeighborhoodInfo` isteği. |
| M2 | Geçti | "Doldur" -> adadaki eve tıkla: ev adadan kalktı, kayıtta `blocks.block1` içinde; nüfus 6460'ta kaldı. |
| M3 | Geçti | "Hasat Et" -> onay "Evet": enerji 46 -> 45, xp +1, altın +360 (pencerede "+360 para"); ev 8. duruma döndü. |
| D1 | Geçti | "Kara Deposu" açıldı: Kapasite 0/4, "Kapasiteyi 8 olarak yükselt" (XML kara kademeleri 4, 8). |
| K1 | Geçti | `PU_DefenseTower.swf`: 3 yer (DT1), "+8 Saat", 5 nakit; satın alınca nakit 97494 -> 97489, `defenseTowerExpTS` ~8 saat sonrası. |
| F1 | Pencere geçti, saat Ruffle'dan | Seçici açıldı: 4 birim, fiyatlar, "20 karşılığında 1 Ek Gün Al". Kalan süre 75:23:59 görünüyor: Ruffle hatası (aşağıda). |
| W1 | Doğrulanamadı | Stadyum girişte kondu (60,73). Tıklayınca "Savaş Oyunları sona erdi"; istemci `GiftBuilding` gönderdi, sunucu oyunları kapattı. İstemcinin tarih kararı (`ZGameTimeUtil.getDateStatus`) Ruffle'da neden "bitti" verdi, bulunamadı. Öneri: sunucu bitiş tarihinden önce gelen `GiftBuilding`'i yok saysın. |
| Hız | Geçti | 85. seviye kayıt (1288 nesne): sunucu istekleri ortanca 161 ms, en uzun 352 ms. Ruffle'ın kendi akıcılığı bulutta ölçülemez (ekran kartı yok). |
| D2 | Geçti | Piyadeye tıkla (taşıma modu, depoda sarı ok) -> depoya tıkla: `add`; birim adadan kalktı, depo `items {U01: 1}`. |
| A2 | Geçti | Yeniden açılışta (F5) depo "Kapasite: 1/4", içinde "Harbiyeli Askerler"; Mahalle evi, kule süresi, Meclis durumu da kayıtta duruyor. |
| D3 | Geçti | "Seç" -> adaya bırak: `placeFromWarehouse` bir kez; yeni numaralı tek birim (10893) adada, depo boş. |
| P1 | Geçti | Elçilik "Tarafsızlık İlan Et" -> "Başla": `immunityStart`; `pvp.immunity` = {expTS: şimdi + ~18 sa (XML "18h"), hIDs: [oyuncu]}. |
| M4 | Geçti | "2. Blok": yedek parça penceresi (`WeaponCenter_PartsGather.swf`) açıldı, 4 parça 6/6, "Bitir" -> Mahalle 20 -> 21, B655-B658 6 -> 0, bina bir kat büyüdü. Konsolda iki `ZGameButton/onOver` hatası: istemcinin kendi kodu (ofset 64-74 `m_onMouseOutCallback`'e bakıp `m_onMouseOverCallback`'i çağırıyor), zararsız. |
| S1 | Geçti | Savaş haritası -> San Topaz II -> 3 müttefik -> 4 birim -> "Savaş!": `addFleet`, saldırı 150 -> 27, karşı saldırı 980 -> 797, enerji -1, ganimet. Müttefik Natalie: `assignConsumable` (A0A), sunucu "%20 güç artışı" uyguladı, `resolveBattle`. |
| Dayanıklılık | Hata yok | 15 dk açık: hata/çökme 0, kare hızı ~6/sn sabit (yazılımla çizim), bellek 2281 -> 3004 MB basamaklı arttı (Ruffle mı oyun mu ayrılamadı, doğrulanamadı). `dayaniklilik.js`. |

**Bot akınları (31 Aralık 2026, `--botraids`): geçti.** Akın vakti gelmiş kayıtla girişte bot kendiliğinden geldi. İşgal
kameranın baktığı yere taşınıp (54,54) düşman tek U01'e indirilerek savaş sonuna kadar oynandı: bayrakta botun adı ve
resmi, "Saldır / Yardım iste", savaş, "kuvvetleri topraklarından sürüldü"; altın +1000, odun +10, petrol +10, alüminyum
+1 ekranda ve kayıtta aynı, bayrak kalktı. İşgal alanındaki ağacı kesmek: oyunun "ek enerji harcar" uyarısı, enerji
46 -> 44 iki tarafta da. Savaşın kapanması için yere düşen yıldızın toplanması gerekiyor (üstüne tıkla).

**Saat hatası (düzeldi, 26 Aralık 2026; Ruffle'ın değil, sayfanın hatasıydı):** `ruffle.html` `serverTime`'ı satır başı
sekmeleriyle verdiği için oyun onu bulamıyor, saat 1970'ten başlıyordu. 12 Kasım'daki "Ruffle `getTimer`'ı yanlış
bağlıyor" açıklaması yanlıştı. Aynı kayıt, aynı sunucu: istek `stamp`'i eski sayfada 45130, yenisinde 1798324112072;
Meclis saldırısı `endTime` artık şimdi + 4 gün (345600 sn). Fabrika süresi (F1) ve Dünya Oyunları (W1) yeni sayfayla
yeniden denenmedi; ikisinin tuhaf sonucu da büyük olasılıkla bundandı.

**F5 denemeleri (kayıp/hata arandı):**
- Birim koy + F5: geçti. Mağazadan Ejder Piyadesi (70 nakit): nakit 97494 -> 97424, `infantry11` adada; F5'ten sonra
  aynı yerde, nakit aynı, kopya nesne yok.
- Savaşa gir + F5: ganimet (altın +185, gümüş +2, xp +1) kayıtta kaldı; F5 adaya açtı, yarım savaş kayıtta duruyor
  (birim canları). **Hata bulundu:** saldırının enerjisi (`BattleHost.state_ChooseEnemyTarget`: hedefin
  `unit.@attackcost`'u, yoksa 1) yalnızca istemcide düşüyordu; kayıtta saldırıdan hemen sonra enerji 46, ekranda 45. F5
  enerjiyi geri veriyordu. Düzeltme ayrı PR'da (`savas-enerji`).
- Arazi satın al + F5: geçti. 14 anahtar ve 2.093.333.741 altın (77 genişlemeden sonra oyunun kendi formülü; mağaza
  kutusu sayının sonunu kesiyor) düştü, genişleme 77 -> 78; F5'ten sonra altın ve genişleme aynı. Yeni arazinin
  ekrandaki yeri görüntüden ayırt edilemedi.
- Bina yerleştir + F5: geçti. Yer `kayit_kur.py` "bosalt" ile açıldı. Küçük Kır Evi: altın -600, kereste -60
  (mağaza fiyatı), `Small Cottage` 1. durumda; tıklayınca enerji -1, xp +1, 1 -> 3 (XML `DefaultHouseStateMachine`:
  1 clickNext 2, 2 energy -1 xp 1 autoNext 3). F5'ten sonra ev aynı yerde ve durumda, para ve enerji aynı.
  Yer yokken ("Buraya yerleştirilemez") para düşmüyor, kayıt değişmiyor.
