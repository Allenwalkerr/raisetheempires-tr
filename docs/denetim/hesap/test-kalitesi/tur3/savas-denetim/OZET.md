# Savaş motorunun bağımsız denetimi (ebc12cc değişiklikleri, 6 Kasım 2026)

Denetçiye yalnızca kod ve istemcinin bayt kodu verildi. Önceki raporları ve commit mesajlarını okumadı. Betikler bu klasörde; `<REPO>` yerine depo kökü yazılır.

| Konu | Sonuç | İstemci kanıtı |
|---|---|---|
| `<against>` çarpanı (birimin tüm türleri, ilk eşleşen) | aynı | `UnitItem.getModifier`, `Battle.onUnitDamageFromConsumable` |
| Zamana yayılan hasar (DoT) | **farklıydı, düzeltildi**: kalkan DoT'u almıyordu | `Battle.onUnitDamageFromConsumable` → `BattleHost.updateUnitHealth` (shields > 0 ve hasar > 0 → kalkan gider, hasar 0) |
| Araştırma hasarı | gerçek kayıtlarda aynı (aşağıya bakın) | `BattleAI.GetAttackingDamage`, `WorldUpgradeManager.getModifiedDamage` |
| Kalkan her şeyi emince en az 1 hasar | aynı | `BattleHost.resolveAttack` |
| CombatChain (önce POOR, sonra GREAT) | aynı | `CombatChain.getChain`, `Chain.getHitValue` |
| İyileştirme hedefi | aynı | `BattleAllyConsumable.createEffect`, `Fleet.getRandomLiveUnitIndexFromFleet` |
| Zar, sıyırma ×0,10, kritik ×1,5, 1 canda bırakmama | aynı | `getDiceRoll`, `resolveAttack` |

**Düzeltilen fark.** Bir birimin üstünde hem kalkan (N75) hem düşmanın DoT'u (N65) varsa:
- **İstemci:** DoT kalkana çarpar, kalkan gider, birimin canı aynı kalır.
- **Sunucu (eski):** canı 20 düşürüyor ve kalkanı bırakıyordu. Kalkan sonra düşmanın bir sonraki vuruşunu da emiyordu.

Yeni test: `test_a_shield_takes_the_damage_over_time`. Eski kodda başarısız (`f2p.jsonl`).

**Kalan küçük farklar (oyunda ulaşılamaz ya da çok nadir, düzeltilmedi):**
- **İki yüzdelik araştırma.** İstemci araştırma hasarını her yükseltmeden sonra 3 basamakta kesiyor; sunucu sonda bir kez kesiyor.
  - Tek araştırmada sonuç, kalkandan sonra kalan hasar 0,01'in altına inmedikçe aynı. Örnek (`research_probe.py`): sunucu 2, istemci 1.
  - İki yüzdelik hasar araştırması aynı birimde olursa sık sık 1 fark çıkar. Oyun verisinde her birimin tek araştırma şablonu var, bu yüzden gerçek kayıtta olmaz.
- **İsabet araştırması.** Aynı durum iki isabet araştırması için de geçerli (`acc_probe.py`).
- **Yan hasar (N80-N82).** Kalkan kontrolü burada da yok, ama bu güçler yalnızca düşmana vuruyor ve düşmanda kalkan yok.
- **Komando bonusu.** Kapalı değil, bu sunucuda ulaşılabilir: `Commando_Assault_Yard` (CAY) mağazada satılık (seviye 25, 40000 altın, deney şartı yok); `BattleHost.resolveAttack` (183-232) CAY etkinken (`CommandoManager.isActive`: durum 23, `lastUpdated`'dan 900 sn) oyuncunun `army` birimlerinin hasarına `commandoAssaultBonusDamage` (30) ekliyor; çarpanlardan (seyir/kritik) önce, `upgradeDamage`'e değil. Düzeltildi: `battle_engine.commando_damage_bonus`. Testi: `test_an_active_commando_yard_adds_its_damage_to_army_units`; eski kodda düşüyor. Not: bonus yalnızca PvP'de değil her savaşta geçerli.

**Testin istemci modeli** (`test/battle_turn_test.py`):
- Model bayt koduna uyuyor.
- `client_dot`'ta kalkan yok. Rastgele turlarda kalkanlı birim çıkmadığı için yukarıdaki fark görünmüyordu; artık ayrı bir testi var.
- Modelin araştırma listesinde XD01+XD02 aynı birimde. Bu kombinasyon gerçek bir kayıtta yok.
