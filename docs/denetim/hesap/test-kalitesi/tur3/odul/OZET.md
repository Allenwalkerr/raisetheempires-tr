# Ödül ölçümü: 17 hayatta kalan mutantın sınıflandırması (tur 3)

Eski satır numaraları eski savaş motoruna aitti; her mutant şimdiki `battle_engine.py` üzerinde yeniden uygulandı
(`harness.py`, zaman aşımlı, CRLF korunur) ve tüm `test/` ile çalıştırıldı. Sonuçlar: `baseline.jsonl`,
sınıflandırma: `siniflandirma.json` (`make_json.py` ile üretildi).

## Sayılar (siniflandirma.json'dan)
- Toplam 17 mutant. Şimdiki kodda hepsi yine hayatta kalıyor (18 çalıştırma: 36 numaralı mutantın eski satırı
  iki yere denk gelebildiği için ikisi de denendi).
- `equivalent`: 4 (36, 186, 187, D32a)
- `log-only`: 13 (261, 263-270, 273-276; hepsi `doLossRewards` içindeki print)
- `gap`: 0, `gap-open`: 0, `killed-now`: 0, `unreachable`: 0, `gone`: 0

## Nedenler (kısa)
- 36 (`damage > 0` -> `>= 0`): hasar bu noktada hiç 0 olmaz; `ceil`'den sonra "kendi hasarı en az 1" kuralı 1 ekler
  ve XML'de negatif hasar araştırması yok.
- 186/187 (`xp = 0` -> `1`/`None`): XML'de beş vuruş türünün hepsinde `xp` ödülü var, değişken her zaman üzerine yazılır.
- D32a (`newPVE` anahtar adı): istemci `metadata.newPVE` değerine yalnız `iffalse` ile bakıyor
  (`PVPManager.onTransactionComplete`); eksik anahtar da `undefined` yani yanlış, 0 ile aynı.
- Diğerleri: yalnız konsol yazısı; gerçek kaynaklar başka, değişmeyen ifadelerle eklenir.

## Yeni test
Yok (kapatılacak boşluk çıkmadı). Üretim koduna dokunulmadı. İstemci ile sunucu arasında şüpheli fark bulunmadı.

## Açık iş
Yok. Not: 36 için "hasar hiç 0 olmaz" kanıtı kod okumasına ve XML aramasına dayanır; tüm girdiler üzerinde
kapsamlı bir tarama yapılmadı (doğrulanamadı).
