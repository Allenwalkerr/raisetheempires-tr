# Bulutta oyunu açıp sınama (Ruffle)

Oyun, Flash öykünücüsü Ruffle ile Chromium'da (Playwright) açılır ve fareyle sürülür. Bulut oturumunda Chromium ve
Playwright kurulu; Ruffle sayfa açılınca unpkg'den (sürüm 0.7.1) gelir.

## 1. Sunucuyu aç (depo kökünden)

```bash
mkdir -p instance && cp savespack/save.db instance/save.db
PYTHONPATH=. python turkce/araclar/emulator/sunucu_emu.py --no-popup --port 5055 --host 127.0.0.1 --no-crash-log --mayhem --worldgames --lefactory --defensetower --neighborhood --warehouses
```

- `sunucu_emu.py` sunucuyu olduğu gibi başlatır; tek farkı AMF kodlayıcısının "nesne referansı" yazmamasıdır. Ruffle
  (0.7.1 ve 2026-11-11 gece sürümü) bu referansları okuyamıyor (`Deserialization not yet implemented for Reference`),
  giriş `TInitRequestFriends.onComplete` içinde düşüyor. Gerçek Flash Player'da bu sorun yok; sunucu kodu değişmedi.
- `savespack/save.db` içindeki kayıtlar: 7 numara 85. seviye "Starter Pack world1" (oturum
  `623fecce-534e-4550-99c9-d2250caf89e5`), 6 numara 75. seviye "Titan_alpha-test" (`c519d7e7-e67f-406d-9f4f-dbb954dd2539`).
  Kopyası `instance/` altında kullanılır; asıl dosya değişmez.

## 2. Oyunu aç ve adımları uygula

```bash
NODE_PATH=$(npm root -g) node turkce/araclar/emulator/oyun_ac.js adimlar.json cikti/
```

`adimlar.json` örneği (85. seviye kayıt, açılıştaki pencereyi kapat, resim al):

```json
{"oturum": "623fecce-534e-4550-99c9-d2250caf89e5",
 "adimlar": [["resim", "acilis"], ["tikla", 489, 477], ["bekle", 5000], ["resim", "sonra"]]}
```

Adımlar: `["tikla", x, y]`, `["bekle", ms]`, `["resim", ad]`, `["surukle", x1, y1, x2, y2]`. Koordinatlar oyun alanının
(1000x750) içindedir. Sunucu günlüğünde istemcinin gönderdiği istekler (`functionName`) ve hatalar görünür.

## Bilinen tuzaklar

- Türkçe için önce `python turkce/kur.py .` (modu `./mods` altına kurar; `mods/mods.conf` değişir, gönderme).
- Saat: 26 Aralık 2026'ya kadar oyunun saati burada 1970'ten başlıyordu (sebep `ruffle.html`, düzeldi; ayrıntı:
  `DENENECEKLER.md`). Tarihe bağlı özellikler artık burada denenebilir.
- Binaları ekranda görmek için `kayit_kur.py` ile bitmiş halde ekle; Kuzgun Saldırısı açılışını atlamak için
  `"oyuncu": {"mayhemEvents": {"DramaStarted": true}}`.

- Ruffle'da ilk tıklama yalnızca odağı alır; `oyun_ac.js` bunu açılışta boş köşeye tıklayarak yapar.
- Basma ve bırakma ayrı karelere düşmeli (aralarda 150 ms); tek `click` bazen oyuna ulaşmıyor.
- Ses katmanı ("Click to unmute") tıklamaları yutar; `oyun_ac.js` onu `unmuteOverlay: "hidden"` ile gizler.
- Bu yol Ruffle'ın davranışını gösterir; Ruffle'ın eksik olduğu yerde (ör. AMF referansları) gerçek Flash Player farklı
  davranabilir. Kesin sonuç yine kullanıcının bilgisayarındaki oyundur.
