# PR #46 dalının bağımsız denetimi (pr46-yedek-inceleme, 4a6bbbb, 76e315f, b9ccafe)

Denetçi önceki raporları okumadı. Ona yalnızca bakımcının 3 isteğini ve kodu verdik. Dal Linux'ta Python 3.12 ile denetlendi; 73 testin hepsi geçti.

## Bakımcının istekleri karşılanıyor mu

| İstek | Hüküm |
|---|---|
| 1. sqlite3 yerine SQLAlchemy | Karşılanıyor. Tek bir hata vardı: F1. |
| 2. backups.db, save.db ile aynı klasörde | Kaynaktan çalışmada, kurulu exe'de ve taşınabilir exe'de karşılanıyor. MyGamesPath `.` dışında bir göreli yolsa karşılanmıyor (F2). |
| 3. `--max-backups` ve 85 seviye hilesi | Karşılanıyor. Elle alınan yedekler artık hiç silinmiyor. Ama onların bir üst sınırı da yok (F3). |

## Bulgular

- **F1 (orta), düzeltildi (yerelde 2c85f18):** backups.db'nin ilk kurulumu yarıda kalırsa bir daha denenmiyordu. Örneğin dosya başka bir programda açıkken eski tabloya `automatic` sütunu eklenemezse, sunucu yeniden başlayana kadar her seviye atlamada istek başarısız oluyordu. Yeni test eski kodda başarısız, düzeltmeyle geçiyor: `test_a_failed_first_setup_of_backups_db_is_done_again_on_the_next_backup`. Kanıt: `initfail.py`.
- **F2 (orta/düşük), açık:** MyGamesPath `saves` gibi göreli bir yolsa save.db `instance/` altına gidiyor (Flask-SQLAlchemy göreli yolu böyle çözüyor), backups.db ise çalışma klasörüne. save.db'nin bu davranışı bu PR'dan önce de vardı. Kanıt: `sim.py`.
- **F3 (tasarım):** Elle alınan yedeklerin sınırı yok. Her hile tıklaması tam bir kayıt kopyası ekliyor.
- **F4 (düşük):** Eski backups.db dosyasındaki "Level N" satırları da "bilerek alınmış" sayılıyor, bu yüzden hiç silinmiyor. Natlies'e yazılacak yanıtta bu zaten söyleniyor.
- **F5 (düşük):** Taşıma sırasında üç sorun var: güvenlik kopyası daha önceki bir güvenlik kopyasının üzerine yazılıyor; `backups.db-journal` dosyası birlikte taşınmıyor; Windows'ta dosya açıksa sunucu başlarken hata veriyor. Veri kaybı olmuyor.
- **F6, F7 (düşük):** Testler içe aktarılırken depo kökündeki backups.db `instance/` altına taşınıyor. MySQL'de BLOB alanı 64 KB ile sınırlı.
- **Bu PR'dan önce de olan sorunlar:**
  - `saved_on` alanı boş bir yedek, kayıt düzenleyici sayfasını çökertiyor.
  - Geri alma, yedeği listedeki sırasıyla seçiyor. Sayfa açıkken bir seviye atlanırsa yanlış yedek geri yüklenebilir.

Eşzamanlılıkta sorun görülmedi: 8 iş parçacığı × 15 yedek (`conc.py`).

## Elle yapılan bozmalar (mutant)

19 bozma denendi: 12'si öldü, 7'si sağ kaldı.
- M7 eşdeğer.
- M9: state_machine'deki seviye atlama "otomatik" sayılmasa test yakalamıyor.
- M13, M14: eski iç içe zincirin taşınması test edilmiyor.
- M15: motorun kapatılması test edilmiyor.
- M17: sunucunun backups.db yolunu bağlaması test edilmiyor.
- M18: eski satırların varsayılan değeri test edilmiyor.

Betik: `mutate.py`.

## Exe denemesi

- Eski `tur2/inceleme/exe_check.py` olduğu gibi çalışmıyor. Exe içine veri dosyası koyulmuyor (`datas=[]`), bu yüzden sunucu veritabanı yoluna gelmeden `questsettings-converted.json` bulunamadığı için çöküyor.
- Yerine yazılan `exe_check_fixed.py` bu dosyaları exe'nin yanına kopyalıyor ve PASS/FAIL satırları yazıyor. Benzetimde (`sim_frozen.py`, `frozen_wrap.py`) sonuçlar şöyle: PR kodu ALL PASS; 4a6bbbb'den önceki kod taşınabilir düzende FAIL.
- Adımlar `docs/DEVIR.md` §3.2'de.

Yollar: `<PY>` = Python, `<LAUNCHER>` = benzersiz yoldaki pytest başlatıcısı (bkz. SORUN-COZUM.md).
