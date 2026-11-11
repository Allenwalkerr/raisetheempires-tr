# Savaş mutantları: ikinci turdan kalanların sınıflandırması

Girdi: `tur2/savas/mut_results.json` (66 kayıt; 46 "survived" + 2 "rewritten" = 48 incelendi).
Her mutant bugünkü koda (`battle_engine.py`, `titan_lab.py`) yeniden uygulandı; önce dar testler (3 dosya), sağ kalanlar için tüm `test/` çalıştırıldı (zaman aşımı sınırlı). Çalıştırıcı: `mut_savas.py`; ham sonuçlar: `narrow.json`, `full.json`, `fix.json`; sonuç: `siniflandirma.json`.

| Sınıf | Adet |
|---|---|
| killed-now (bugünkü testler zaten öldürüyor) | 10 |
| equivalent (davranış değişmez) | 12 |
| log-only (yalnız yazı/günlük) | 10 |
| unreachable (oyunda çalışamaz) | 10 |
| gone (kod yeniden yazılmış) | 2 |
| gap (gerçek açık, bu turda kapatıldı) | 4 |
| gap-open | 0 |

## Kapatılan 4 açık (hepsi test/battle_turn_test.py)

| Mutant | Ne bozuluyordu | Yeni test | Beklenen değerin kaynağı |
|---|---|---|---|
| G1012 | Kayıtta haritanın ustalığı yoksa 0 yerine 1 ile başlıyordu: ilk zaferde 0. adaya bedava bit | `test_the_first_win_of_a_new_map_starts_its_mastery_at_zero` | İstemci `ThreeBitArray` (2 bit/ada, `BITS_PER_VALUE=2`, `ALL_BITS=3`), `client.three_bit_value` |
| G1486 | Güç (consumable) cevabında `metadata` nesnesi kayboluyordu | `test_every_answer_to_a_power_carries_its_metadata` | `PVPManager.onTransactionComplete`: `rawResult.metadata.newPVE` okunuyor |
| G354 | Güçle son istilacı birimi öldürünce püskürtme bitmiyordu, istilacı kayıtta kalıyordu | `test_a_power_that_kills_the_last_invader_unit_ends_the_repel` | N04 = 30, karaya iki kat (XML) = 60 > 5; vuruşla kazanma yolundaki sonuçla aynı olmalı |
| G689 | Görev savaşında güçle çağrılan müttefik: açık yerine biten görevler seçiliyordu | `test_a_quest_fight_with_an_ally_power_has_the_units_of_the_quests_task` | `questSettings`: QW250 → Q250 → baddie'ler `gameSettings` XML'inden |

Her biri mutantla başarısız, mutantsız geçiyor (`f2p.jsonl`). Yeni yardımcı: `client_settings.three_bit_value`.

## Kapatılmayanlar ve nedeni (kısa)
- unreachable: tek can kalan birim (A81, A125), türsüz birim (A154), Titan seviye üstü yedeği (A160/A161: son kayıt level 1000), `unlockCost`'suz kilitli parça yok (A290/A296), `session["battle"]` hiç karışık None üretmiyor (G733), ikincil güç zaten alt türle ayrılıyor (G1298), en küçük doğrudan hasar 5 (G1509).
- equivalent: `newPVE` anahtarı olmasa da istemci için yanlış sayılır (G3), "AI tried" işaretçisinin içeriği hiçbir yerde okunmuyor (A99, A101, A102, G1364) vb.; hepsi `siniflandirma.json` içinde tek satır gerekçeyle.
- Not: A36/A37'nin ilk koşuda bulunan satırı yanlıştı (iki aynı metin); doğru satırda (143) yeniden koşuldu.

## Sunucu-istemci farkı
Şüpheli fark bulunmadı. Ustalık biçimi (2 bit/ada) istemcinin `ThreeBitArray` sınıfıyla uyumlu.

## Sonuç
Tüm `test/`: 429 geçti (normal), 429 geçti (ters sıra). Üretim koduna dokunulmadı.
