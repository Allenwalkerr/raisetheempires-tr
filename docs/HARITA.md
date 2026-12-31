# Proje haritası: Raise the Empires Türkçe

Bu sayfa projedeki her parçanın ne işe yaradığını ve nerede durduğunu anlatır. İlk kez bakan biri (insan ya da yapay zekâ) buradan başlamalı. Sorunlar ve çözümleri için bkz. [SORUN-COZUM.md](SORUN-COZUM.md), son durum ve sıradaki işler için bkz. [DEVIR.md](DEVIR.md).

## Oyunun yapısı

- **İstemci:** 2013'te kapanan Zynga oyununun Flash istemcisi, `assets/ZGame.109338.swf`. Kodu değiştirilmez; gerekirse küçük bayt yamaları yapılır (`client_patches.py`). Oyunun kuralları bu dosyada yazılıdır. Sunucu bir şeyi hesaplarken doğru cevap istemcinin kodudur.
- **Sunucu:** Python 3.12 ve Flask. Zynga'nın sunucusunun yerini tutar. İstemci AMF biçiminde istek gönderir (`/files/empire-s.assets.zgncdn.com/assets/109338/127.0.0.1flashservices/gateway.php`, Ruffle için `/127.0.0.1flashservices/gateway.php`). Sunucu oyuncunun kaydını `save.db`'de tutar.
- **İstemcinin çoğu işi kendisi yapar.** Sunucu çoğunlukla aynısını kayda yazar. Sunucu yanlış kaydederse oyun o an doğru görünür, sayfa yenilenince (F5) bozulur.

## Sunucunun Python dosyaları

Başlatılan program `empires-server.py` depo kökündedir; diğer modüller `sunucu/` klasöründedir. `empires-server.py` başlarken `sunucu/`'yu Python yoluna ekler; testler (`test/conftest.py`) ve PyInstaller (`build-tools/empires-server.spec`, `pathex`) de aynısını yapar. Bu yüzden modüller birbirini `import battle_engine` diye, klasör adı olmadan içe aktarır.

| Dosya | Ne yapar |
|---|---|
| `empires-server.py` | Ana sunucu (~3300 satır). Flask rotaları, AMF ağ geçidi, `performAction` adımları, satın alma, pazar, kayıt düzenleyici (`/save-editor`), site dışı istek koruması, 500 sayfası. `configure_app(app)` sunucunun kurulumudur; testler de onu kullanır. |
| `save_engine.py` | Kaydın yüklenmesi ve yazılması, kayıt kilidi, yedekler (`backups.db`, en fazla 20), kayıt doğrulama, eski pickle kayıtların çevrilmesi, çökme günlüğü. |
| `kayit_dosyasi.py` | Kaydı dosya olarak indirme ve yükleme (`/save-editor/indir`, `/save-editor/yukle`): dosya biçimi, SHA-256, denetimler. |
| `save_migration.py` | Eski sürüm kayıtlarını yeni sürüme taşır (0.02a → … → 0.08a). |
| `battle_engine.py` | Savaş hesabı: zar, hasar, kritik ve sıyırma vuruşları, destek eşyaları (consumable), yapay zekânın hamlesi, ödüller. İstemcinin `BattleAI`, `Battle`, `CombatChain`, `UnitItem` kodlarını izler. |
| `state_machine.py` | Binaların ve nesnelerin durum makineleri (inşaat, üretim, tıklama). |
| `quest_engine.py`, `quest_settings.py` | Görevler: açılma, ilerleme, ödüller; `gated_quests` ve `reward_overrides` kancaları. |
| `game_settings.py`, `init_settings.py`, `language_settings.py`, `mod_engine.py` | Oyun ayarlarının (XML) okunması, sunucu ayarları (`RaiseTheEmpires.ini`), dil ve mod sistemi (`mods/`). |
| `logger.py` | Dünya günlüğü. |
| `quest_trees.py` | Mini seriler (QT…), istemci yamasıyla birlikte. |
| `megaseries.py` | Mega seriler (MS02–MS04). |
| `event_buildings.py` | Parça etkinlikleri: yanardağ, göktaşı, derin deniz sondajı, kasırga, nükleer. |
| `titan_lab.py` | Titan laboratuvarı (TL01): parça kilidi, etkinleştirme, ödül savaşı. |
| `treasure_vault.py` | Hazine kasası (TV01). Asıl ödül tabloları kayıp, tablolar bizim. |
| `slot_machine.py` | Küresel PvP'nin slot makinesi. |
| `bounty_center.py` | Ödül avcısı merkezi (BCB). |
| `mayhem.py` | Kuzgun Saldırısı: Meclis'e saldırı, füze savunma kulesi, yeniden inşa. Varsayılan kapalı, `--mayhem` ile açılır. |
| `world_games.py` | Dünya Oyunları: stadyum, 17 günlük görev, altın madalyayı birimle değiştirme, kupa. Varsayılan kapalı, `--worldgames` ile açılır. |
| `le_factory.py` | Sınırlı Sürüm Birim Fabrikası (LEF1): haftada 4 birim, parçalarla. Haftalık liste bizim kuralımız, orijinal veri değil. Varsayılan kapalı, `--lefactory` ile açılır. |
| `warehouses.py` | Birim depoları (WHS1, WHN1, WHA1): birimi depoya koyma (`add`), çıkarma (`placeFromWarehouse`), kademe yükseltme (parçalarla), depo görevleri. Varsayılan kapalı, `--warehouses` ile açılır. |
| `neighborhood.py` | Mahalle (BB24): evleri binaya taşıma, toplu hasat ve blok bonusu, mürettebat yeri, 2. ve 3. blok parçaları. Varsayılan kapalı, `--neighborhood` ile açılır. |
| `defense_tower.py` | Savunma Kulesi (DT1/DT2): kule görevleri, enerji içeceğiyle 8 saatlik süre uzatma. Varsayılan kapalı, `--defensetower` ile açılır. |
| `pvp_immunity.py` | Elçilik kalkanı (IMM): kalkanı başlatma ve komşu yeriyle uzatma. |
| `parts_building.py` | Parçayla açılan binalar: aşama geçerken parçaları envanterden alır. |
| `bot_empires.py` | Çevrimdışı küresel PvP için 15 bot imparatorluk; denge ölçümü docstring'de. |
| `bot_raids.py` | Bot akınları: girişte, en çok 4 saatte bir, bir bot oyuncunun adasında yer işgal eder. Varsayılan kapalı, `--botraids` ile açılır; sıklık `RaiseTheEmpires.ini` `[Raids] hours`. |
| `occupation.py` | Oyuncunun kendi adasındaki işgalin etkisi: iki kat enerji, püskürtme ödülü, yardımcı ekibiyle püskürtme. |
| `leaderboards.py` | Liderlik tabloları (kupa düğmesi): puan sayma, sıralama, ödüller, haftalık sekme değişimi. Varsayılan açık, `--no-leaderboards` ile kapanır. |
| `client_patches.py` | İstemciye uygulanan küçük bayt yamaları. |
| `black_market.py` | Kara Borsa takası (`tradeForPart`): hurda, nadir kaynak ve altın karşılığı parça. Deneyi kapalı. |
| `revive_allies.py` | PvP'de ölen müttefikleri nakitle canlandırma (`reviveAllies`). Deneyi kapalı. |

## Klasörler

| Klasör | İçinde ne var |
|---|---|
| `assets/` | İstemci SWF'leri ve oyun verisi. En önemlisi `assets/29oct2012/gameSettings_with_fixes.xml`: birimler, eşyalar, görevler, savaş ayarları. `sol_assets_*`: oyuncuların Flash önbelleğinden toplanmış eski asset'ler. |
| `templates/` | Oyun sayfası, kayıt düzenleyici, giriş sayfası, JS (`templates/js/session.js` oturum çerezini yazar). Oyun sayfalarının (`home.html` Flash, `nodebug.html`, `ruffle.html`) ortak çerçevesi `oyun_cerceve.html` + `css/oyun.css`: arkada oyunun hikâye ve yükleme sahnelerinden kayan bir duvar (`oyun_sayfasi.sahne_duvari`, doğrudan `assets/`'tan), önde oyunun çavuşu ve komandosu; başlıkta seviye ve XP (`sunucu/oyun_sayfasi.py`). Yalnızca oyunun kendi resimleri: `img/oyun/*.png` oyunun SWF'lerinden olduğu gibi çıkarıldı (`img/oyun/kaynaklar.json`, `turkce/araclar/swf_resimleri.py`); test `test/oyun_sayfasi_test.py` her resmi yeniden çıkarıp karşılaştırır. |
| `mods/` | Modlar. `mods/gameRevision_107829_settings` kapalı kalmalı: mini ve mega serileri siler. |
| `turkce/` | Türkçe sürüm: `turkce/mod/turkce` (çeviri modu), `turkce/araclar` (araçlar), `turkce/baslatici`, `turkce/kur.py`. |
| `turkce/araclar/emulator/` | Bulutta oyunu Ruffle ile açıp sınama: `sunucu_emu.py`, `oyun_ac.js`, `kayit_kur.py`, `dayaniklilik.js`; sonuçlar `DENENECEKLER.md`. |
| `turkce/araclar/` | `swf_resimleri.py` (SWF içindeki resimleri listeler/çıkarır), `abc.py` (istemcinin AVM2 bayt kodunu söker), `ceviri.py` (çeviri çıkar/kontrol/üret), `sozluk.json`, yazı tipi yamaları, `pvp_yenilgi.py` (eksik PvP yenilgi penceresini üretir). |
| `test/` | Testler (pytest). Ayrıntı aşağıda. |
| `docs/` | Bu belgeler ve denetim raporları. |
| `build-tools/`, `redist/`, `.github/` | Windows kurulum paketi ve GitHub CI (Linux, Python 3.14). `build-tools/empires_inno_setup.iss` tek kurulum dosyasını (`empires-setup.exe`) yapar; Türkçe yamayı (`turkce/mod/turkce`) da kurup açar. CI her dalda testleri çalıştırıp kurulum dosyasını derler; yalnızca `main` birleşmesinde tek bir sürüm yayınlar (`vYYYY.AA.GG.N`, örneğin `v2026.11.12.1`: günün N'inci birleşmesi) ve eski sürümleri siler. Sürüm notlarını `build-tools/surum_notlari.py` birleşen PR başlıklarından yazar. |
| `allies/` | Hazır müttefik (komşu) adaları, JSON. |

## Testler

- **Çalıştırma:** depo kökünden `PYTHONPATH=. python -m pytest -q test/`. Windows'ta aynı anda iki pytest çalıştırılamaz. Sebebi `empires-server.py` içindeki `tendo.singleton` kilidi; ayrıntı için bkz. SORUN-COZUM.md.
- **`test/conftest.py`:**
  - Testler metin editörü açamaz.
  - Günlük dosyası ve önbellek geçici klasöre yazılır.
  - Sunucu `configure_app` ile bir kez kurulur. Gerçek kurulumu isteyen test `server` fixture'ını kullanır.
  - Testler depo klasörüne bir dosya yazarsa bütün koşu başarısız sayılır.
- **`test/client_settings.py`:** oyun XML'ini sunucudan bağımsız okur ve beklenen değerleri buradan verir.
- **Testlerin konuları:**
  - `battle_turn_test.py`: istemcinin savaş kodunun Python kopyası; her tur onunla karşılaştırılır.
  - `session_layer_test.py`: AMF üzerinden uçtan uca testler. Yardımcılar: `batch`, `new_save`, `stored`, `raw_record`.
  - `server_setup_test.py`: sunucu kurulumu, Host kontrolü, 500 sayfası.
  - Diğer dosyalar birer modülü test eder.
- **Kalite ölçümü** (beklenen değerin kaynağı, bozma denemeleri): [denetim/test-kalitesi.md](denetim/test-kalitesi.md).

## Belgeler

| Belge | Konu |
|---|---|
| `README.md`, `README.en.md` | Kurulum ve oyuncu için anlatım |
| `docs/DENETIM.md` | Bütün denetimlerin özeti ve düzeltme durumu |
| `docs/denetim/*.md` | Çekirdek ve savaş denetimleri, yeniden denetimler, test kalitesi |
| `docs/denetim/hesap/` | Denetimlerde kullanılan ölçüm betikleri (yeniden çalıştırılabilir) |
| `docs/SORUN-COZUM.md` | Bilinen tuzaklar, hata ve çözümleri |
| `docs/DEVIR.md` | Son durum, açık işler, yeni oturuma devir |
| `docs/YOL-HARITASI.md` | Sıradaki işlerin ölçüme dayalı sırası (sayılar: `docs/denetim/hesap/yol-haritasi/olcum.py`) |

## Git düzeni

- **Depo:** `Allenwalkerr/raisetheempires-tr`, uzak adı `tr`.
- **Ana dal:** `main`; yerelde adı `turkce`.
- **İş akışı:** her iş kendi dalında yapılır. "gönder" denince dal push edilir ve Türkçe bir PR açılır. Birleştirmeyi kullanıcı yapar.
- **Commit ve PR'larda yapay zekâ ibaresi kullanılmaz.**
- **Upstream:** `AcidCaos/raisetheempires`, uzak adı `origin`. Bizim temelimiz upstream'in `a499313` commit'i.
