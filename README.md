![Empires & Allies](templates/img/logo.png "Empires & Allies logo")

# Raise the Empires — Türkçe

Zynga'nın 2013'te kapanan Facebook oyunu **Empires & Allies**'ı bilgisayarında oynamanı sağlayan
[Raise the Empires](https://github.com/AcidCaos/raisetheempires) projesinin **Türkçe ve geliştirilmiş** sürümü.

Asıl proje Raise the Empires ekibine aittir; bu repo onun üzerine kuruludur ve aynı **GPL-3.0** lisansıyla
dağıtılır. Orijinal açıklama: [README.en.md](README.en.md).

## Bu sürümde neler var?

**Türkçe oyun**
- Menüler, eşyalar, binalar, birimler, görevler, kampanya, karakter konuşmaları, mini diziler ve duyurular
  Türkçe — oyunda görülen metinlerin ~%99'u (25.000'den fazla metin).
- Oyunun yazı tiplerinde olmayan **ğ, ı, İ, ş** harfleri yazı tiplerine eklendi; diyalog pencerelerindeki
  yazı tiplerine de Türkçe harfler eklendi.

**Düzeltmeler**
- 66. seviyeden sonra görev ödülüyle seviye atlarken oluşan çökme.
- Kayıt dosyasının yedeklerle şişmesi (yedekler artık ayrı `backups.db` dosyasında; kayıt 2 MB'tan 0,3 MB'a indi).
- Sayfayı yenileyince kaybolan **kilit açmaları** (birim, eşya, kaynak, araştırma binası) ve parayla yapılan
  işlemler (görev adımı ödeme, ödül satın alma, tam iyileştirme, görev yeniden başlatma, toplu hasat…).
- Yarıda kalan isteklerde kaydın bozulması (hata olursa kayıt isteğin öncesine geri alınır).
- Ücretsiz eşyalarda ve eksik nesnelerde çökmeler, modların hiç yüklenmemesi, siteler arası istek koruması.
- Sayfayı yenileyince geri gelen ya da kaybolan **para ve eşyalar**:
  - genişleme bedeli (altın ve anahtar);
  - görev adımını nakitle tamamlama;
  - bina satışından gelen altın;
  - hızlandırma bedeli;
  - mana eşyası ve mana satın alma;
  - parçalı binalarda kullanılan parçalar;
  - nakitle bitirilen binanın durumu;
  - komşulara karşı kazanılan Özgürlük Tahvilleri.
  - yol yapımının altın bedeli (parça başına 20 altın).
  - Elçilik kalkanı (PvP dokunulmazlığı): başlatılan kalkan ve 3 nakitlik uzatmalar.
  - Arkadaş ziyaretinde hızlandırma yardımı: işi bitirmiyor, oyundaki gibi %20 hızlandırıyor.
  - İşgale karşı satın alınan savunma mürettebatı (yuva başına 1 nakit).
  - Pazara konan birimler (önce adadaki boştaki birimler, kalanı envanterden).
- **Savaş:**
  - hasar hesabı oyunun kendi koduyla aynı (yan hasar, araştırma, kalkan, vuruş türü);
  - zamana yayılan hasarı da kalkan alıyor;
  - Titan'lar kara gücünden 2 kat hasar alıyor.
- **Parça etkinlikleri:** gün, oyunun saymasıyla aynı şekilde UTC'ye göre değişiyor (Türkiye saatiyle 03:00).

**Yeni özellikler**
- **Mini diziler** (çok bölümlü özel görev dizileri): sunucuda hiç yoktu, sıfırdan yazıldı. Oyun dosyaları
  eksiksiz olan 7 dizi oynanabilir. Oyunun kendi kodundaki bir hata (dizi binasının yerleştirilememesi)
  sunucu tarafından düzeltilerek gönderiliyor (`client_patches.py`).
- **Mega diziler** (deneysel): MS02, MS03, MS04.
- **Parça etkinlikleri** (deneysel): Yanardağ, Göktaşı, Derin Deniz Sondajı, Kasırga ve Nükleer Santral
  sırayla gelir. Her biri oyuncuya özel süreyle başlar; her gün bir parça kendiliğinden gelir, binayı ne
  kadar erken çalıştırırsan ödül o kadar büyük olur, süre dolarsa teselli ödülü verilir (`event_buildings.py`).
  Eksik ekran ve resimlerin yerine var olanlar kullanılır.
- **Titan Laboratuvarı** (deneysel): parasıyla ya da öncekini toplayarak açılan parçalar kaydedilir; Titan
  savaşlarını sunucu da yürütür, kazanınca parçası verilir (`titan_lab.py`).
- **Hazine Kasası** (deneysel): 26. seviyede görevle gelir; anahtarla ya da nakitle dört kasa açılır, anahtar
  bitince 24 saatte bir bedava anahtar gelir. Asıl ödül listeleri kayıp olduğundan oyunun slot makinesi
  ödüllerinden kuruldu (`treasure_vault.py`).
- **Slot makinesi** (deneysel): boks eldiveni düğmesiyle açılan yabancılar çubuğundaki jetondan girilir; jetonla
  ya da nakitle çevrilir, ödüller oyunun kendi listesinden gelir (`slot_machine.py`). Çubuktaki bayrağa basma:
  PvP'den çıkma penceresinin dosyası kayıp.
- **Ödül Merkezi** (deneysel): 20. seviyede görevle gelir; enerjiyle bir saatliğine çalıştırılır, açıkken
  en çok 10 seviye düşük oyunculara karşı kazanılan savaşlar Özgürlük Tahvili verir (`bounty_center.py`).
- **Kuzgun Saldırısı / Meclis** (deneysel, varsayılan kapalı): sunucu `--mayhem` ile açılınca mürettebatı tam Meclis'e
  saldırı gelir; 4 gün içinde füze savunma kulesi (AMS) kurulursa püskürtülür, kurulmazsa Meclis yeniden inşa edilir
  (`mayhem.py`). Oyunda henüz denenmedi.
- **Dünya Oyunları (Savaş Oyunları)** (deneysel, varsayılan kapalı): sunucu `--worldgames` ile açılınca 15. seviyeden
  sonra adada stadyum belirir, 17 günlük görev altın madalya verir, 5 madalya bir altın birimle (Bull Tank,
  Varun denizaltısı, Horten bombardıman uçağı) değiştirilir; 19 günün sonunda katılana kupa (WGS2) verilir
  (`world_games.py`). Oyunda henüz denenmedi.
- **Sınırlı Sürüm Birim Fabrikası** (deneysel, varsayılan kapalı): sunucu `--lefactory` ile açılınca mağazada
  "LE Unit Factory 01" (LEF1) görünür; fabrika her hafta dört eski sınırlı sürüm birimi, her biri için 4 farklı
  parçayla sunar. **Haftalık liste Zynga'nın asıl listesi değil**, bizim kuralımızdır (`le_factory.py`). Oyunda
  henüz denenmedi.
- **Savunma Kulesi** (deneysel, varsayılan kapalı): sunucu `--defensetower` ile açılınca 10. seviyede görevle Savunma
  Kulesi 1, 25. seviyede Kule 2 gelir; kule enerji içeceği (B48) kullanılarak ya da 5 nakitle 8'er saat çalıştırılır
  (`defense_tower.py`). Gerçek parayla satılan Kule 3 gelmez. Kule çalışırken bot akınları (aşağıda) çevresindeki 4x4
  kareye ve o karenin değdiği binalara inmez. Oyunda henüz denenmedi.
- **Mahalle (Neighborhood)** (deneysel, varsayılan kapalı): sunucu `--neighborhood` ile açılınca 18. seviyede görevle
  Mahalle binası gelir (75000 altın); içine evler taşınır (3 blok, blok başına 5 yer, 5. yer mürettebatla açılır),
  evler tek tıkla toplanır, dolu bloğa %5 / %7 / %10 altın bonusu verilir (`neighborhood.py`). 2. ve 3. blok için
  gereken parça penceresi (`PU_NeighborhoodParts.swf`) dosyalarda yok; yerine başka binanın parça penceresi
  gönderilir (aynı alanlar, farklı resim). Oyunda henüz denenmedi.
- **Liderlik tabloları** (`--no-leaderboards` ile kapanır): kupa düğmesi oyunun kendi tablolarını açar. Sen, bu
  bilgisayardaki öbür kayıtlar ve oyunun müttefikleri sıralanır; yeterli puana ulaşınca ödülünü "Topla" ile alırsın
  (`leaderboards.py`).
- **Bot akınları** (varsayılan kapalı, `--botraids` ile açılır): 8. seviyeden sonra, sen yokken bir bot imparatorluk
  adanda 5x5 karelik bir yeri işgal eder. Bayrağa tıklayıp "Saldır" dersen oyunun kendi savaşı açılır; kazanınca 1000
  altın, 10 odun, 10 petrol ve her madenden 1 alırsın. İşgal altındaki binalarda işler iki kat enerji ister;
  adandan bir şey alınmaz, dokunmazsan işgal 2 gün dolunca oyuna sonraki girişinde kalkar. Akın yalnızca oyuna girerken,
  en çok 4 saatte bir gelir (özelliği açtıktan sonraki ilk girişte gelmez); `RaiseTheEmpires.ini`
  içinde `[Raids]` başlığı altında `hours = 8` gibi bir satırla sıklığı değiştirebilirsin (en az 1). Elçilik kalkanı
  ve oyundaki küresel PvP'yi kapatma düğmesi akını önler, çalışan Savunma Kulesi yalnızca çevresini korur (`bot_raids.py`, `occupation.py`).
- **Birim depoları** (deneysel, varsayılan kapalı): sunucu `--warehouses` ile açılınca hava, deniz ve kara depoları
  (WHS1, WHN1, WHA1) mağazada görünür; 23. seviyede görevle de gelir. Adadaki ya da envanterdeki birimi depoya
  sürükleyip koyabilir, tekrar çıkarabilir, parçalarla depoyu büyütebilirsin (`warehouses.py`). Oyunda henüz denenmedi.

## Kurulum

### Kolay yol: tek kurulum dosyası (Windows)

Bu deponun [Releases](https://github.com/Allenwalkerr/raisetheempires-tr/releases/latest) sayfasından
`empires-setup.exe` dosyasını indirip çalıştırın. Python gerekmez. Kurulum paketi:

- sunucuyu (`empires-server.exe`) ve oyun dosyalarını kurar;
- **Türkçe yamayı kurar ve açar** (bileşen listesinde "Turkce yama", varsayılan seçili);
- isteğe bağlı olarak Flash'lı Chromium 82'yi kurar (Flash'lı başka tarayıcınız yoksa seçin).

Releases sayfasında her zaman tek bir sürüm vardır: en son hâli. `main` dalına her birleşmede yenisi yayınlanır
(numarası tarihtir, örneğin `v2026.11.12.1`) ve eskisi kaldırılır. Sürüm notunda o sürümde nelerin değiştiği yazar.
Güncellemeden önce kaydınızı yedekleyin (`Belgeler\My Games\RaiseTheEmpires\save.db`).

**Başka bilgisayarda sürdürmek:** oyun sayfasındaki "Kaydı indir" kaydınızı tek dosya (`.rtekayit`) olarak indirir.
Öbür bilgisayarda giriş sayfasındaki "Kayıt dosyasından yükle" ile açın; oradaki kayıtlara dokunmaz.

Varsayılan kapalı özellikler (Bot akınları, Mahalle, birim depoları, Savunma Kulesi, Dünya Oyunları, Birim Fabrikası, Kuzgun
Saldırısı) kurulum klasöründeki `RaiseTheEmpires.ini` dosyasının `[Features]` bölümünden açılır: örneğin
`neighborhood = true`. Bunlar oyunda henüz tam denenmedi; açmadan önce kaydınızı yedekleyin.

### Kaynaktan çalıştırma (geliştirici)

1. Resmi Raise the Empires kurulumunu yap (oyunun Flash'lı tarayıcısı ve klasörleri onunla gelir):
   [son sürüm](https://github.com/AcidCaos/raisetheempires/releases/latest).
2. Python 3.12 kur, bu repoyu indir ve bağımlılıkları yükle:
   ```
   pip install -r requirements.txt
   ```
3. Repo klasöründe `RaiseTheEmpires.ini` dosyası oluştur (resmi kurulumdakini örnek alabilirsin):
   ```
   [InstallFolders]
   InstallPath=<bu repo klasörü>
   MyGamesPath=<kayıtların duracağı klasör>
   ```
4. Türkçe yamayı kur:
   ```
   python turkce/kur.py
   ```
5. Sunucuyu başlat ve oyunu Flash'lı tarayıcıda `http://127.0.0.1:5005/` adresinden aç:
   ```
   python empires-server.py
   ```

Windows 11'de oyun gri ekranda kalırsa resmi kurulumdaki Chromium'u `--no-sandbox` ile başlatın.
`turkce/baslatici/` klasöründe yedek alıp sunucuyu ve oyunu tek tıkla açan örnek bir başlatıcı var.

## Çeviri araçları (`turkce/araclar/`)

| Araç | Ne yapar |
|---|---|
| `ceviri.py cikar / kontrol / uret` | Çevrilecek metinleri çıkarır, çevirileri denetler (yer tutucular, harfler), Türkçe `en_US.xml` üretir |
| `ceviri/parca_*.json` | Bütün çeviriler (İngilizce → Türkçe) |
| `yazi_tipi_yamala.py`, `yazi_tipi_tamamla.py` | Oyunun SWF yazı tiplerine Türkçe harfleri ekler |
| `abc.py` | Oyunun ActionScript kodunu okumak için küçük bir çözücü (sınıflar, metotlar, çağrılar) |

Çeviride hata görürsen ilgili `ceviri/parca_*.json` dosyasını düzeltip `uret` ile yeniden üretebilirsin.

## Lisans

GPL-3.0 — bkz. [LICENSE](LICENSE). Empires & Allies, Zynga'nın markasıdır; bu proje oyunu korumak amacıyla
gönüllüler tarafından yapılmıştır.
