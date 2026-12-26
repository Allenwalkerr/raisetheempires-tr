"""Kaydı dosya olarak indirme ve başka bilgisayarda yükleme (empires-server.py: /save-editor/indir, /save-editor/yukle).

Dosya bir JSON metnidir:
    format    "raisetheempires-kayit"
    surum     dosya biçiminin sürümü (DOSYA_SURUMU)
    ad, seviye, kayit_surumu, tarih   yalnızca dosyayı açıp bakan için; yüklerken kullanılmaz
    sha256    verinin (sıkıştırılmamış msgpack) özeti: yarım inmiş ya da bozulmuş dosya kayda yazılmaz
    veri      base64(zlib(msgpack(kayıt)))

Veri save.db'deki biçimdedir (msgpack), bu yüzden kayıt eksiksiz geri gelir (JSON sayı anahtarlarını metne çevirirdi).
flask-session'ın kendi çözücüsü kullanılmaz: çözemediğini pickle ile açar, dışarıdan gelen bir dosyada bu kod
çalıştırabilir. Yedekler (backups.db) dosyaya girmez.
"""
import base64
import binascii
import hashlib
import json
import re
import zlib

import msgspec

from save_engine import validate_save

BICIM = "raisetheempires-kayit"
DOSYA_SURUMU = 1
UZANTI = ".rtekayit"
EN_BUYUK_DOSYA = 6 * 1024 * 1024
# Açılmış hâli: küçük bir dosya belleği dolduramasın (boş listeler bellekte 70 katına çıkıyor). 85. seviye kayıt 0,3 MB.
EN_BUYUK_KAYIT = 4 * 1024 * 1024
EN_DERIN_KAYIT = 100  # iç içe liste ve sözlük; daha derini sunucunun kayıt çözücüsünü (decode_objects) taşırır

# Oturumun kendi anahtarları, kaydın parçası değil; "backup" eski sürümlerin iç içe yedek zinciri (move_nested_backups)
KAYIT_DISI = ("_permanent", "_flashes", "session_id", "backup")


class KayitDosyasiHatasi(Exception):
    """Dosya yüklenemez; metni oyuncuya gösterilir."""


def dosya_yap(save, tarih):
    """Kaydın dosyası (bytes)."""
    kayit = {k: v for k, v in save.items() if k not in KAYIT_DISI}
    veri = msgspec.msgpack.encode(kayit)
    bilgi = kayit["user_object"]["userInfo"]
    return json.dumps({
        "format": BICIM,
        "surum": DOSYA_SURUMU,
        "ad": bilgi["worldName"],
        "seviye": bilgi["player"]["level"],
        "kayit_surumu": kayit.get("save_version"),
        "tarih": tarih.isoformat(timespec="seconds"),
        "sha256": hashlib.sha256(veri).hexdigest(),
        "veri": base64.b64encode(zlib.compress(veri, 9)).decode("ascii"),
    }, ensure_ascii=False, indent=1).encode("utf-8")


def dosya_adi(save, tarih):
    """Dosya sistemlerinin kabul ettiği bir ad: harf, rakam ve tire dışındakiler tireye döner."""
    bilgi = save["user_object"]["userInfo"]
    ad = re.sub(r"[\W_]+", "-", bilgi["worldName"]).strip("-")[:40] or "imparatorluk"
    return "%s-sv%d-%s%s" % (ad, bilgi["player"]["level"], tarih.strftime("%Y-%m-%d"), UZANTI)


def dosya_oku(dosya, sunucu_surumu, coz=lambda kayit: kayit):
    """Dosyadaki kayıt (dict). Yüklenemeyecek bir dosyada KayitDosyasiHatasi; bir şey yazmaz.
    `coz`: sunucunun save.db'den okurken yaptığı çevirme (decode_objects). Denetim onun sonucuna bakar: çevrilince
    kayıt olmaktan çıkan bir dosya save.db'ye girerse bütün kayıtların sayfalarını bozar."""
    if len(dosya) > EN_BUYUK_DOSYA:
        raise KayitDosyasiHatasi("Dosya çok büyük, bu bir oyun kaydı değil.")
    try:
        zarf = json.loads(dosya.decode("utf-8-sig"))
    except (ValueError, RecursionError):  # UnicodeDecodeError da bir ValueError
        zarf = None
    if not isinstance(zarf, dict) or zarf.get("format") != BICIM:
        raise KayitDosyasiHatasi("Bu dosya bir oyun kaydı değil ya da yarım inmiş.")
    if zarf.get("surum") != DOSYA_SURUMU:
        raise KayitDosyasiHatasi("Bu dosyayı oyunun daha yeni bir sürümü yapmış. Önce oyunu güncelleyin.")
    try:
        # sınırı aşan ya da yarım kalan veri burada kısa kalır, özeti tutmaz
        veri = zlib.decompressobj().decompress(base64.b64decode(zarf.get("veri"), validate=True), EN_BUYUK_KAYIT)
        saglam = hashlib.sha256(veri).hexdigest() == zarf.get("sha256")
        kayit = msgspec.msgpack.decode(veri) if saglam else None
    except (TypeError, ValueError, binascii.Error, zlib.error, msgspec.DecodeError, RecursionError):
        kayit = None
    if kayit is None:
        raise KayitDosyasiHatasi("Dosya bozulmuş (özeti tutmuyor). Yeniden indirip deneyin.")
    if _derin_mi(kayit) or not _kayit_mi(kayit := coz(kayit)):
        raise KayitDosyasiHatasi("Dosyadaki kayıt eksik ya da hatalı.")
    # sürümler "0.08a.2026_08_13" gibi yazılır, metin sırası tarih sırasıdır; eski kaydı giriş yeni sürüme taşır
    if str(kayit.get("save_version") or "") > sunucu_surumu:
        raise KayitDosyasiHatasi("Bu kayıt oyunun daha yeni bir sürümünden. Önce oyunu güncelleyin.")
    return {k: v for k, v in kayit.items() if k not in KAYIT_DISI}


def _derin_mi(kayit):
    """İç içe listeler ve sözlükler EN_DERIN_KAYIT'tan derin mi (kendini çağırmadan sayar)."""
    kat = [kayit]
    for _ in range(EN_DERIN_KAYIT):
        kat = [alt for x in kat if isinstance(x, (dict, list))
               for alt in (x.values() if isinstance(x, dict) else x)]
        if not kat:
            return False
    return True


def _kayit_mi(kayit):
    """validate_save'e ek olarak: sayfaların ve oyuna girişin (initUser) her kayıtta okuduğu parçalar."""
    if not (isinstance(kayit, dict) and all(isinstance(k, str) for k in kayit) and validate_save(kayit)):
        return False
    user_object = kayit["user_object"]
    pvp, player = user_object.get("pvp"), user_object["userInfo"]["player"]
    return (isinstance(pvp, dict) and isinstance(pvp.get("invaders"), dict)
            and isinstance(user_object["userInfo"]["world"].get("objects"), list)
            and isinstance(player.get("inventory"), dict) and isinstance(player["inventory"].get("items"), dict)
            and isinstance(user_object.get("experiments"), dict)
            and isinstance(kayit.get("quests"), list)
            and all(isinstance(q, dict) and {"name", "complete", "progress", "completedTasks"} <= q.keys()
                    for q in kayit["quests"])
            and isinstance(kayit.get("profilePic"), (str, type(None)))
            and isinstance(kayit.get("fleets"), (dict, type(None))))
