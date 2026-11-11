# Görevler ve etkinlikler: bağımsız denetim (10 Kasım 2026)

Denetçi yalnızca kodu, istemcinin bayt kodunu ve oyun XML'ini kullandı; DENETIM.md'yi ve eski raporları okumadı. Kodu değiştirmedi. Her modülde 6-8 elle bozma (mutant) denedi. Başlangıçta 7 modülün testleri: 61 geçti.

Her iddia kontrol edilmeden kabul edilmedi. "Kontrol" sütunu, iddiayı bizim kendimizin yeniden kontrol edip etmediğini gösterir.

## En önemli bulgular

| Bulgu | Kontrol | Sonuç |
|---|---|---|
| Ödül Merkezi yalnızca bot ve kayıtlı oyunculara karşı tahvil veriyor. İstemci ise rakibin seviyesini en son `player.neighbors[uid].level`'da arıyor. | Doğru: `BountyCenterManager.calculateAndAwardPayout` | **Düzeltildi** (`bounty_center._opponent_level` komşulara da bakıyor). Testi: `test_neighbors_pay_bonds`; eski kodda düşüyor. |
| Slot makinesinde `PVPService.slotMachineSpinBuy` boş cevap alıyor, nakit F5'te geri geliyor. | **Yanlış.** `PVPManager.doBuySlotMachineSpin` istemcide hiçbir yerden çağrılmıyor. Düğme `PVPManager.slotMachineSpin`'i kullanıyor, sunucu da onda nakdi düşüyor. | Değişiklik yok. |
| `UserService.useItem` boş cevap alıyor. | **Yanlış.** İlk eşleşen dal (`use_item_response`) çalışıyor. Aynı ad için ikinci bir `elif` daha var ama oraya hiç ulaşılmıyor. | Değişiklik yok. |
| Etkinlik bitişi: sunucu yerel tarihi, istemci UTC'yi kullanıyor. | Düzeltildi (PR #7): `event_buildings._today` artık UTC tarihi veriyor, istemci gibi. | Kapandı. |
| Bounty Center'da soğuma süresi sunucuda hiç denetlenmiyor (`cooling_period` hiç çağrılmıyor). | Doğru (`grep`). Normal istemci soğuma bitmeden düğmeyi zaten açmıyor. | **Düzeltildi.** İstemci (`BountyCenterPopup.selectMode`): hazırken yalnızca "etkinleştir", soğurken yalnızca "soğumayı atla" (12 nakit, `skipCooling`), etkinken pencere kapanır. Sunucu artık bunun dışındaki isteği yok sayıyor (`bounty_center.is_cooling`, 10 sn gecikme payı). Testleri: `test_no_activation_while_active_or_cooling_unless_skipping`, `test_cooling_period_variants`; eski kodda düşüyorlar. |

## Modüllerin oynanmaya hazır olma durumu (denetçinin değerlendirmesi)

| Modül | Durum | Hayatta kalan bozmalar |
|---|---|---|
| Parça etkinlikleri | Oyunda denenmeli | 4/7: süre ve sınır satırları test edilmiyor |
| Titan Laboratuvarı | Kâğıt üstünde hazır | 0/6. Kazanınca istemci 3 parçayı yalnızca kendi tarafında ekliyor (`BattleMechlab.showWonPopup`: `addToInventory(ödül, PRIZE_COUNT 3)`, sunucuya çağrı yok); sunucu da bir kez 3 ekliyor (`titan_lab.battle_won`). Aynı. |
| Hazine Kasası | Oyunda denenmeli | 4/7: 24 saatlik bedava anahtar süresi test edilmiyor |
| Slot makinesi | Çevirme çalışıyor | 2/7 |
| Ödül Merkezi | Oyunda denenmeli | 3/7 |
| Mega diziler (MS02-04) | Oyunda denenmeli | 3/7 |
| Mini diziler (7 dizi) | 7 dizi için hazır | 3/8: ödül görevindeki `continue` korumasını ve sembol denetimini test yakalamıyor |

## Oyun dosyalarında olup sunucuda yapılmamış özellikler

Denetçi istemcideki bütün `Servis.metot` çağrılarını (199) sunucunun karşıladıklarıyla karşılaştırdı. Bu karşılaştırmayı biz yeniden çalıştırmadık. Boş cevap alanlar ve dosyalarının durumu:

| Özellik | Dosyalar | Değerlendirme |
|---|---|---|
| Çekiliş (Raffle) | 11 dosyanın 8'i eksik | yapılamaz |
| Dünya Oyunları | 10'un 3'ü eksik (ana pencere dahil) | yapılamaz |
| Casusluk Merkezi | 10'un 5'i eksik | yapılamaz |
| Esir kampı, kapsül evler, karaborsa, drone merkezi | çoğu eksik | yapılamaz |
| Meclis / Mayhem | 8'in 1'i eksik | Bir deneyle (`empire_buildable_mayhem_master`) kapalı. Başlatma ve durdurma kaydı da yok. Orta büyüklükte bir iş, oyunda denenmesi gerekir. |
| Süper Cevher | 14'ün 3'ü eksik | belki; doğrulanmadı |
| Sınırlı birim fabrikası (süre uzatma, seviye kapısı) | 6'nın 3'ü eksik (yalnızca resimler) | belki; doğrulanmadı |

Arkadaş ve sapan (Zlingshot) çağrıları: istemci cevaptan önemli bir şey okumuyor ya da çevrimdışı oyunda gerçek arkadaş yok. Eklemeye değmez.

Para veya eşya el değiştiren ama sunucunun boş cevap verdiği çağrılar (istemci tarafı tek tek doğrulanmadı): `buyBack`, `buyMOTDItem`, `buyUnlimitedEnergy`, `purchaseAmmoRefill`, `purchaseManaRefill`, `reviveUnits`, `superOreOrder`, `unitDropRevealAll`, `unitDropSwitchUnit`, `tradeForPart`. Sıradaki tur bunlarla başlamalı.
