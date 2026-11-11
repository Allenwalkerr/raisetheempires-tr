# Kayıt (save) mutantları: 3. tur özeti

Ne yapıldı: 2. turdaki üç dosyadaki bütün mutantlar (56 + 32 + 60 = 148) bugünkü kodda, TÜM test takımına (430 test, `test/`)
karşı yeniden ölçüldü; her mutant için en çok 300 sn süre verildi (hiçbiri zaman aşımına uğramadı). Mutant, 2. turdaki
JSON'daki `original`/`mutant` satırından metne bakarak kuruldu (`remut3.py`). Sonuçlar: `remut_*.json`.

## Sayılar (hepsi komut çıktısından)

| Dosya | Denetimde hayatta | 2. tur sonunda öldürülen | Şimdi öldürülen (yeni test öncesi) | Kalan |
|---|---|---|---|---|
| save_engine.py | 56 | 43 | 41 | 15 |
| save_migration.py | 32 | 30 | 30 | 2 |
| empires-server.py (kayıt kısmı) | 60 | 28 | 48 | 12 |

Kalan 29 mutantın sınıfı:

| Sınıf | save_engine | save_migration | sunucu |
|---|---|---|---|
| gap (kapatıldı, yeni testle) | 4 | 0 | 0 |
| gap-open | 0 | 0 | 0 |
| equivalent (davranış değişmez) | 1 | 0 | 3 |
| log-only (yalnız yazı/log) | 8 | 2 | 9 |
| gone / noop (kayıtta kurulamadı) | 1 + 1 | 0 | 0 |

- "gone" (153): satır sonradan yeniden yazılmış. Aynı işleç bugünkü metne uygulandı (iki değişken), ikisi de öldü.
- "noop" (202): 2. tur kaydında özgün satır ile mutant aynı. Eski kaynaktan mutmut 2.5.1 ile yeniden üretilince
  `XXsocialLevelGoodXX` çıktı; o da öldü (`remut_supp_*.json`).
- 2. turda öldürülmüş sayılıp bugün hayatta kalan (gerileme) yok.

## Kapatılan açıklar (yeni testler, f2p.jsonl'de kanıt: mutantla başarısız, mutantsız geçer)

1. `crash_log = True` varsayılanı (mutant 0, 1): `test/save_backup_test.py::test_the_crash_log_is_on_until_the_server_is_set_up`
   (taze içe aktarma, ayrı süreçte; beklenen değer: çökme günlüğü `--no-crash-log` ile kapatılır, yani varsayılan açık).
2. `lookup_objects_by_item_name` süzgeci (mutant 22): `test_objects_are_looked_up_by_their_item_name` (görev sayımları
   bunu kullanır; beklenen değer elle yazılmış nesne listesinden).
3. `defer_save_writes` bitince `g.pending_saves` silinmiyordu (mutant 161): `test/save_server_test.py::test_another_save_is_written_at_once_after_a_deferred_block`
   (blok normal ya da hatayla bitince, aynı istekte başka kayıt hemen yazılmalı; yoksa bekleme listesinde kalıp kaybolur).

Test sayısı 430 iken 434 oldu (3 yeni test, biri iki parametreli); 434'ü de geçiyor (normal ve ters sırada).

## Şüpheli üretim hatası

Bulunmadı. Not: `create_backup` içindeki `copy.deepcopy` (mutant 102) gereksiz görünüyor: `store_backup` sözlüğü hemen
pickle'layıp sıkıştırıyor, bu yüzden `copy.copy` ile davranış aynı (equivalent). Kod değiştirilmedi.
