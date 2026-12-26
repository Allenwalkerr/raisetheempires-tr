"""Kaydı dosya olarak indirme ve yükleme (sunucu/kayit_dosyasi.py), gerçek sunucu üzerinden: save.db geçici klasörde.

Beklenen değerler testte yazılan kayıttan ve kuraldan gelir: kayıt eksiksiz geri gelir, bozuk ya da yabancı bir dosya
hiçbir şeyi değiştirmez, eski kayıt yedeklenir. Dosyalar bozulurken biçim burada elle kurulur (`dosya`)."""
import base64
import copy
import hashlib
import io
import json
import os
import pickle
import zlib
from datetime import datetime

import msgspec
import pytest

empires_server = __import__('empires-server')
import game_settings
import kayit_dosyasi
import logger
import save_engine

with open(os.path.join(os.path.dirname(__file__), "init_user.json")) as f:
    INIT_USER = json.load(f)


@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    monkeypatch.setattr(logger.socketio, "emit", lambda *args, **kwargs: None)
    monkeypatch.setattr(empires_server.settings, "crash_log", False)


def kayit(ad="Çığ Ülkesi", **extra):
    """Yedeklerin (BACKUP_KEYS) tutmadığı parçalar da var: avatar, Titan savaşı, son savaş, tanımadığımız bir anahtar;
    JSON'un bozacağı bir sözlük de (sayı anahtarlı)."""
    user_object = copy.deepcopy(INIT_USER)
    user_object["userInfo"]["worldName"] = ad
    user_object["userInfo"]["player"]["level"] = 42
    save = dict(user_object=user_object, quests=[{"name": "Q0516", "complete": False, "expired": False,
                                                  "progress": [0], "completedTasks": 0}],
                battle=[[10], None, {3: 7}, None], fleets={"fleet1_5": ["U01,10,0,0,0"]}, population=7, saved="seed",
                saved_on=1_600_000_000.0, save_version="0.08a", original_save_version="0.05a",
                profilePic="9_ArtCP_100.png", mechlab={"prize": "XU01"}, last_battle=[[1]], lost_units=[2],
                ileride_eklenen={"a": 1})
    save.update(extra)
    return save


def oyuncu(app, save=None):
    client = app.test_client()
    if save is None:
        return client, None
    with client.session_transaction() as stored_save:
        stored_save.update(save)
    return client, client.get_cookie("session").value


def saklanan(app, sid):
    with app.app_context():
        found = app.session_interface.sql_session_model.query.filter_by(session_id="session:" + sid).first()
        return None if found is None else msgspec.msgpack.decode(bytes(found.data))


def kayit_sayisi(app):
    with app.app_context():
        return app.session_interface.sql_session_model.query.count()


def indir(client):
    response = client.get("/save-editor/indir")
    assert response.status_code == 200
    return response.data


def yukle(client, data, **form):
    return client.post("/save-editor/yukle", data={"dosya": (io.BytesIO(data), "kayit.rtekayit"), **form})


def oynanan(save):
    """Kaydın oyuna ait hâli: yüklerken değişmesi gereken iki değer (kayıt zamanı, kimlik) ve oturumunki dışında."""
    save = {k: v for k, v in copy.deepcopy(save).items() if k not in ("saved_on", "_permanent")}
    del save["user_object"]["userInfo"]["player"]["uid"]
    return save


def dosya(save, veri=None, **zarf):
    """Dosya biçimi elle: kayit_dosyasi.py başındaki tanım."""
    veri = msgspec.msgpack.encode(save) if veri is None else veri
    return json.dumps({"format": "raisetheempires-kayit", "surum": 1, "sha256": hashlib.sha256(veri).hexdigest(),
                       "veri": base64.b64encode(zlib.compress(veri)).decode(), **zarf}).encode()


def test_kayit_baska_bilgisayara_eksiksiz_tasinir(server):
    """İndirilen dosya, içinde hiç kayıt olmayan bir sunucuya giriş sayfasından yüklenir."""
    client, sid = oyuncu(server, kayit())
    data = indir(client)
    with server.app_context():
        server.session_interface.sql_session_model.query.delete()  # başka bilgisayar: save.db boş
        empires_server.db.session.commit()

    yeni, _ = oyuncu(server)
    response = yukle(yeni, data, yeni="1")

    assert (response.status_code, response.headers["Location"]) == (302, "/home.html")
    yeni_sid = yeni.get_cookie("session").value
    assert oynanan(saklanan(server, yeni_sid)) == oynanan(kayit())
    assert kayit_sayisi(server) == 1
    assert "Çığ Ülkesi" in yeni.get("/home.html").get_data(as_text=True)


def test_indirilen_dosyanin_adi_ve_bilgisi(server):
    client, _ = oyuncu(server, kayit("Çığ/Ülkesi: 2"))
    response = client.get("/save-editor/indir")
    from werkzeug.http import parse_options_header
    kind, options = parse_options_header(response.headers["Content-Disposition"])
    assert kind == "attachment"
    assert options["filename"] == "Çığ-Ülkesi-2-sv42-%s.rtekayit" % datetime.now().strftime("%Y-%m-%d")
    zarf = json.loads(response.data)
    assert (zarf["ad"], zarf["seviye"], zarf["kayit_surumu"]) == ("Çığ/Ülkesi: 2", 42, "0.08a")


def test_oturum_ve_yedekler_dosyaya_girmez(server):
    client, _ = oyuncu(server, kayit(backup={"message": "eski zincir"}))
    veri = zlib.decompress(base64.b64decode(json.loads(indir(client))["veri"]))
    assert not {"_permanent", "backup", "session_id"} & set(msgspec.msgpack.decode(veri))


def test_giris_sayfasindan_yuklenen_acik_kayda_dokunmaz(server):
    """Tarayıcıda başka bir imparatorluk açıkken: o olduğu gibi kalır, dosya yeni bir imparatorluk olur. Aynı kaydın
    dosyası bile olsa iki kayıt iki ayrı oyuncudur (kimlik oturumdan gelir: get_zid)."""
    client, sid = oyuncu(server, kayit())
    data, before = indir(client), saklanan(server, sid)

    assert yukle(client, data, yeni="1").status_code == 302

    yeni_sid = client.get_cookie("session").value
    assert yeni_sid != sid and saklanan(server, sid) == before and kayit_sayisi(server) == 2
    assert save_engine.list_backups({"session_id": sid}) == []
    with server.test_request_context():
        from flask import session
        session.sid = yeni_sid
        beklenen = game_settings.get_zid()
    assert saklanan(server, yeni_sid)["user_object"]["userInfo"]["player"]["uid"] == beklenen


def test_duzenleyiciden_yuklenen_kaydin_yerine_gecer_ve_eskisi_yedeklenir(server):
    kaynak, _ = oyuncu(server, kayit("Eski Bilgisayar"))
    data = indir(kaynak)
    client, sid = oyuncu(server, kayit("Buradaki", yalniz_burada=1))

    assert yukle(client, data).status_code == 302

    assert client.get_cookie("session").value == sid
    # yalniz_burada da gitmeli: iki kaydın karışımı değil, dosyadaki kayıt
    assert oynanan(saklanan(server, sid)) == oynanan(kayit("Eski Bilgisayar"))
    [(backup_id, _)] = save_engine.list_backups({"session_id": sid})
    yedek = save_engine.load_backup({"session_id": sid}, backup_id)
    assert yedek["user_object"]["userInfo"]["worldName"] == "Buradaki"


def test_yuklemeden_onceki_yedek_kaydin_tamamini_geri_getirir(server):
    """Düzenleyicinin öbür yedekleri avatarı, Titan savaşını... tutmaz; yüklenen dosya hepsini değiştirdiği için bu
    yedek hepsini tutar. Geri getirince yüklenen dosyadan bir şey kalmaz."""
    client, sid = oyuncu(server, kayit("Buradaki", yalniz_burada=1, profilePic="8_HansCP_100.png",
                                       mechlab={"prize": "XU02"}))
    assert yukle(client, dosya(kayit("Gelen", yalniz_dosyada=1))).status_code == 302

    assert client.post("/save-editor", data={"restore0": "x"}).status_code == 302

    geri = oynanan(saklanan(server, sid))
    beklenen = oynanan(kayit("Buradaki", yalniz_burada=1, profilePic="8_HansCP_100.png", mechlab={"prize": "XU02"},
                             saved="seededit"))  # düzenleyici kaydı "edit" diye damgalar
    assert geri == beklenen
    # geri getirmeden önceki hâl (yüklenen dosya) de bütün olarak yedekte
    assert client.post("/save-editor", data={"restore0": "x"}).status_code == 302
    assert saklanan(server, sid)["yalniz_dosyada"] == 1 and "yalniz_burada" not in saklanan(server, sid)


def test_ham_kayittan_gelen_isaret_kaydi_silmez(server):
    """whole_save yalnızca yedeğin işaretidir; ham düzenleyiciye yazılırsa kaydın öbür parçaları yerinde kalır."""
    client, sid = oyuncu(server, kayit())
    yazi = json.dumps({"whole_save": True, "user_object": kayit()["user_object"], "quests": []})
    assert client.post("/save-editor", data={"savegame": yazi, "message": "x"}).status_code == 302
    assert saklanan(server, sid)["mechlab"] == {"prize": "XU01"}


def test_isgalcisi_olmayan_kayit_oyuncu_listesini_bozmaz(server):
    save = kayit()
    del save["user_object"]["pvp"]
    client, _ = oyuncu(server, kayit("Sağlam"))
    with server.test_request_context():
        [bilgi] = empires_server.get_sessions_info([save])
    assert (bilgi["pvpNumOccupiers"], bilgi["pvpNumOccupiersNotDefended"], bilgi["pvpInfo"]) == (0, 0, None)


@pytest.mark.parametrize("sayi", [float("inf"), float("-inf"), float("nan")])
def test_duzenleyici_sonsuz_sayiyla_da_acilir(server, sayi):
    """Kaydı onaran sayfa budur: ham düzenleyiciye yazılmış Infinity ya da NaN onu kapatmamalı."""
    save = kayit()
    save["user_object"]["userInfo"]["player"].update(xp=sayi, cash=sayi)
    save["user_object"]["userInfo"]["world"]["resources"].update(coins=sayi, wood=sayi)
    page = oyuncu(server, save)[0].get("/save-editor").get_data(as_text=True)
    assert "<textarea" in page and page.count("Şimdi 0<") == 8  # puan, para, odun, xp; dört maden zaten 0


def test_bozuk_kaydi_onaran_dugmeler_gorunur(server):
    save = kayit()
    save["user_object"]["userInfo"]["player"]["level"] = "x"
    client, _ = oyuncu(server, save)
    page = client.get("/save-editor").get_data(as_text=True)
    onar = "/patch/user_object/userInfo/player/level/int/85"
    assert "Kayıt bozuk ya da yok." in page and 'href="%s"' % onar in page
    client.get(onar)
    assert "Kayıt bozuk ya da yok." not in client.get("/save-editor").get_data(as_text=True)


class Bomba:
    def __reduce__(self):
        return os.putenv, ("RTE_PICKLE_CALISTI", "1")


def bozuk(alan, deger):
    save = kayit()
    save[alan] = deger
    return dosya(save)


def bitleri_bozuk():
    zarf = json.loads(dosya(kayit()))
    veri = msgspec.msgpack.encode(kayit("Başka"))
    return json.dumps({**zarf, "veri": base64.b64encode(zlib.compress(veri)).decode()}).encode()


def oyundan_sil(*yol):
    """Kaydın user_object'inden bir parçayı çıkarır."""
    save = kayit()
    yer = save["user_object"]
    for anahtar in yol[:-1]:
        yer = yer[anahtar]
    del yer[yol[-1]]
    return dosya(save)


def derin(kat):
    ic = []
    for _ in range(kat - 1):
        ic = [ic]
    return ic


YUKLENMEZ = {
    # save.db'den okunurken BattleContext'e dönen kayıt: bütün kayıtların sayfalarını bozardı
    "savaş sanılan kayıt": (lambda: bozuk("type", "BattleContext"), "eksik ya da hatalı"),
    "savaş sanılan kayıt 2": (lambda: bozuk("__type__", "BattleContext"), "eksik ya da hatalı"),
    "savaş sanılan oyuncu": (lambda: bozuk("user_object", dict(kayit()["user_object"], type="BattleContext")),
                             "eksik ya da hatalı"),
    "çok derin": (lambda: bozuk("ileride_eklenen", derin(980)), "eksik ya da hatalı"),
    "işgalcileri yok": (lambda: oyundan_sil("pvp"), "eksik ya da hatalı"),
    "xp'si yok": (lambda: oyundan_sil("userInfo", "player", "xp"), "eksik ya da hatalı"),
    "binaları yok": (lambda: oyundan_sil("userInfo", "world", "objects"), "eksik ya da hatalı"),
    "envanteri yok": (lambda: oyundan_sil("userInfo", "player", "inventory"), "eksik ya da hatalı"),
    "deneyleri yok": (lambda: oyundan_sil("experiments"), "eksik ya da hatalı"),
    "görevi eksik": (lambda: bozuk("quests", [{"name": "Q0516", "complete": False}]), "eksik ya da hatalı"),
    "boş": (lambda: b"", "oyun kaydı değil"),
    "resim": (lambda: b"\x89PNG\r\n\x1a\n\xff", "oyun kaydı değil"),
    "başka json": (lambda: b'{"user_object": {}}', "oyun kaydı değil"),
    "json listesi": (lambda: b"[1]", "oyun kaydı değil"),
    "iç içe json": (lambda: b"[" * 200_000, "oyun kaydı değil"),
    "yarım inmiş": (lambda: dosya(kayit())[:-200], "oyun kaydı değil"),
    "özeti tutmayan": (bitleri_bozuk, "bozulmuş"),
    "özetsiz": (lambda: dosya(kayit(), sha256=None), "bozulmuş"),
    "verisiz": (lambda: dosya(kayit(), veri=None, sha256="x").replace(b'"veri"', b'"baska"'), "bozulmuş"),
    "pickle": (lambda: dosya(None, veri=pickle.dumps(kayit())), "bozulmuş"),
    "yeni dosya biçimi": (lambda: dosya(kayit(), surum=2), "güncelleyin"),
    "yeni oyun sürümü": (lambda: bozuk("save_version", "0.09a"), "güncelleyin"),
    "oyuncusuz": (lambda: bozuk("user_object", {}), "eksik ya da hatalı"),
    "kayıt yerine liste": (lambda: dosya([1]), "eksik ya da hatalı"),
    "görevsiz": (lambda: bozuk("quests", None), "eksik ya da hatalı"),
    "görevi bozuk": (lambda: bozuk("quests", ["Q1"]), "eksik ya da hatalı"),
    "avatarı bozuk": (lambda: bozuk("profilePic", 5), "eksik ya da hatalı"),
    "filoları bozuk": (lambda: bozuk("fleets", []), "eksik ya da hatalı"),
}


@pytest.mark.parametrize("yeni", [{}, {"yeni": "1"}], ids=["düzenleyici", "giriş"])
@pytest.mark.parametrize("ad", YUKLENMEZ)
def test_yuklenemeyen_dosya_hicbir_seyi_degistirmez(server, ad, yeni):
    yap, neden = YUKLENMEZ[ad]
    client, sid = oyuncu(server, kayit("Buradaki"))
    before = saklanan(server, sid)

    response = yukle(client, yap(), **yeni)

    assert response.status_code == 400 and neden in response.get_data(as_text=True)
    assert saklanan(server, sid) == before and kayit_sayisi(server) == 1
    assert client.get_cookie("session").value == sid
    assert save_engine.list_backups({"session_id": sid}) == []


def test_elle_kurulan_dosya_yuklenir(server):
    """Yukarıdaki dosyalar biçim yüzünden değil, bozuldukları yer yüzünden geri çevriliyor."""
    client, sid = oyuncu(server, kayit("Buradaki"))
    assert yukle(client, dosya(kayit("Gelen"), backup={}, _permanent=False)).status_code == 302
    assert saklanan(server, sid)["user_object"]["userInfo"]["worldName"] == "Gelen"


def test_pickle_calistirilmaz():
    with pytest.raises(kayit_dosyasi.KayitDosyasiHatasi):
        kayit_dosyasi.dosya_oku(dosya(None, veri=pickle.dumps(Bomba())), "0.08a")
    # putenv os.environ'a yazmaz; alt süreç görür
    import subprocess, sys
    out = subprocess.run([sys.executable, "-c", "import os; print(os.environ.get('RTE_PICKLE_CALISTI'))"],
                         capture_output=True, text=True).stdout.strip()
    assert out == "None"


def test_acilinca_dev_olan_dosya_bellegi_doldurmaz(monkeypatch):
    """Sınırdan büyük açılan veri, özeti doğru olsa da alınmaz."""
    veri = msgspec.msgpack.encode(kayit())
    monkeypatch.setattr(kayit_dosyasi, "EN_BUYUK_KAYIT", len(veri))
    assert kayit_dosyasi.dosya_oku(dosya(kayit()), "0.08a")["population"] == 7
    monkeypatch.setattr(kayit_dosyasi, "EN_BUYUK_KAYIT", len(veri) - 1)
    with pytest.raises(kayit_dosyasi.KayitDosyasiHatasi):
        kayit_dosyasi.dosya_oku(dosya(kayit()), "0.08a")


def test_cok_buyuk_dosya_okunmaz(server, monkeypatch):
    client, sid = oyuncu(server, kayit("Buradaki"))
    data = dosya(kayit())
    monkeypatch.setattr(kayit_dosyasi, "EN_BUYUK_DOSYA", len(data) - 1)
    response = yukle(client, data)
    assert response.status_code == 400 and "çok büyük" in response.get_data(as_text=True)
    monkeypatch.setattr(kayit_dosyasi, "EN_BUYUK_DOSYA", len(data))
    assert yukle(client, data).status_code == 302


def test_dosyasiz_istek_ve_kayitsiz_indirme(server):
    client, sid = oyuncu(server, kayit("Buradaki"))
    assert client.post("/save-editor/yukle", data={}).status_code == 400
    assert saklanan(server, sid)["user_object"]["userInfo"]["worldName"] == "Buradaki"
    assert oyuncu(server)[0].get("/save-editor/indir").status_code == 404


def test_sayfalarda_dugmeler_var(server):
    client, _ = oyuncu(server, kayit())
    assert 'href="/save-editor/indir"' in client.get("/home.html").get_data(as_text=True)
    editor = client.get("/save-editor").get_data(as_text=True)
    assert 'href="/save-editor/indir"' in editor and 'name="dosya"' in editor and 'name="yeni"' not in editor
    giris = client.get("/login.html").get_data(as_text=True)
    assert 'action="/save-editor/yukle"' in giris and 'name="yeni"' in giris
