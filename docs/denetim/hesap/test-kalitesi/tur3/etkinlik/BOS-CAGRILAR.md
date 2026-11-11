# Boş cevap alan para ve eşya çağrıları (11 Kasım 2026)

Sunucu bu çağrılara `dummy_response()` ile cevap veriyor. İstemci tarafı bayt kodundan izlendi. Deney koşullarını biz kendimiz yeniden kontrol ettik; sunucu bu deneylerin hiçbirini ayarlamıyor (`grep` boş).

| Çağrı | İstemcide açılma koşulu | Sonuç |
|---|---|---|
| `UserService.buyBack` | `BattleBasePopup.allowUnitBuyBack`: `empire_pricetest_unitbuyback > 2` | Açılmıyor, saklanacak bir şey yok |
| `UserService.buyMOTDItem` | MOTD satışı: `empire_motd2` / `empire_motd_scrolling` (eşleme kuralı doğrulanmadı) | Açılmıyor. Açılırsa `buy_item_response` ile aynı iş. |
| `UserService.buyUnlimitedEnergy` | `PromoManager.meetsCriteriaUnlimitedEnergy`: `empire_unlimited_energy == 2` | Açılmıyor. Açılırsa nakit, `unlimitedEnergyTS`, `unlimitedEnergyIndex` saklanmalı. |
| `UserService.purchaseAmmoRefill` | `PlayerAmmo.variantAmmoMasterOn` (deney adı doğrulanmadı) | Açılmıyor |
| `UserService.purchaseManaRefill` | Doğrulanmadı | Sunucu manayı hiç saklamıyor (yalnızca başlangıçta `{"value": 100}`). Bedel istemcinin bildiği mana tavanına bağlı. Düşük öncelik, açık. |
| `WorldService.reviveUnits` | `CombatBarUIItem.initMessageTab`: `empire_combat_revive_unit > 2` | Açılmıyor |
| `PVPService.reviveAllies` | `empire_revive_allies == 2` | Açılmıyor |
| `UserService.superOreOrder` | Süper cevher madeni yerleşince | Para ya da eşya değişmiyor. Sunucu sabit bir sıra veriyor; F5'te bir şey kaybolmuyor. |
| `UserService.unitDropRevealAll` / `unitDropSwitchUnit` | `unclaimedUnits` hep boş | Ulaşılamıyor |
| `BlackMarketHelperService.tradeForPart` | `empire_blackmarket_master == 3` | Açılmıyor; dosyaları da eksik |

Aynı denetimde bulunan ve düzeltilenler (`bos-cagrilar` dalı):
- **Görev adımını parayla tamamlama (`buyQuestTask`):** istemcinin 8 penceresi de nakdi düşüp aynı tutarı `cost` alanında gönderiyor. Sunucu düşmüyordu; artık düşüyor.
- **Komşu savunma davetine geç gelen cevap ve kaydı olmayan komşu:** istek artık düşmüyor.
- **Mini dizilerin ödül görevi koruması:** oyunda sunulan 7 dizinin hiçbirinde `rewardQuest` yok, bu satıra oyunda ulaşılmıyor.
- **Pazara bina/birim koyma:** istemci adadaki birimleri de kilitliyor (`MarketHost.updateWorldUnits` → `WorldUnitManager.holdUnit`). Oyunda denenmeden yazılmadı.
