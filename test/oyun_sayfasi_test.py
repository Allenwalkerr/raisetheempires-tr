"""The game page (templates/oyun_cerceve.html, sunucu/oyun_sayfasi.py): only the game's own pictures, the header's
level and XP bar, and the names the Flash client and the page's scripts need."""
import copy
import glob
import hashlib
import json
import os
import re
import time
import urllib.parse
import xml.etree.ElementTree as ET

import pytest

import oyun_sayfasi

empires_server = __import__('empires-server')
import logger

TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
XML = os.path.join(TOP, "assets", "29oct2012", "gameSettings_with_fixes.xml")
PAGES = ("/home.html", "/nodebug.html", "/ruffle.html")

with open(os.path.join(os.path.dirname(__file__), "init_user.json")) as f:
    INIT_USER = json.load(f)


def required_xp():
    """<levels> of the settings file the client gets: level -> requiredXP, read with ElementTree."""
    root = ET.parse(XML).getroot()
    return {int(level.get("num")): int(level.get("requiredXP")) for level in root.find("levels")}


def game_picture_hashes():
    """SHA-1 of every picture under assets/, the game's own files, read here without oyun_sayfasi."""
    return {hashlib.sha1(open(p, "rb").read()).hexdigest()
            for p in glob.glob(os.path.join(TOP, "assets", "**", "*"), recursive=True)
            if p.lower().endswith((".png", ".jpg", ".jpeg", ".gif")) and os.path.isfile(p)}


SOURCES = os.path.join(TOP, "templates", "img", "oyun", "kaynaklar.json")


def taken_out_of_the_game(path):
    """True if path is one of templates/img/oyun's pictures and has exactly the pixels of the SWF bitmap that
    kaynaklar.json names (taken out again here with turkce/araclar/swf_resimleri.py)."""
    Image = pytest.importorskip("PIL.Image")
    import sys
    sys.path.insert(0, os.path.join(TOP, "turkce", "araclar"))
    import swf_resimleri
    name = os.path.relpath(path, os.path.dirname(SOURCES)).replace(os.sep, "/")
    sources = json.load(open(SOURCES, encoding="utf-8"))
    if name not in sources:
        return False
    swf, bitmap = sources[name]
    found, tables = swf_resimleri.bitmaps(os.path.join(TOP, swf))
    again = swf_resimleri.picture(*found[bitmap], tables)
    saved = Image.open(path)
    return saved.size == again.size and saved.convert("RGBA").tobytes() == again.convert("RGBA").tobytes()


@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    monkeypatch.setattr(logger.socketio, "emit", lambda *args, **kwargs: None)
    monkeypatch.setattr(empires_server.settings, "crash_log", False)


def player_client(server, level=1, xp=0, name="Anadolu"):
    user = copy.deepcopy(INIT_USER)
    user["userInfo"]["player"].update(level=level, xp=xp)
    user["userInfo"]["worldName"] = name
    client = server.test_client()
    with client.session_transaction() as save:
        save.update(user_object=user, quests=[])
    return client


def test_the_xp_bar_runs_from_the_levels_requiredxp_to_the_next_ones():
    xp = required_xp()
    assert (xp[1], xp[2]) == (0, 7)  # the table the expectations below are made from
    assert oyun_sayfasi.xp_araligi(1, 3) == {"simdi": 3, "bas": 0, "son": 7, "oran": 42.9}  # 3/7
    middle = (xp[40] + xp[41]) // 2
    assert oyun_sayfasi.xp_araligi(40, middle) == {
        "simdi": middle, "bas": xp[40], "son": xp[41],
        "oran": round((middle - xp[40]) / (xp[41] - xp[40]) * 100, 1)}
    assert oyun_sayfasi.xp_araligi(2, xp[3] + 5)["oran"] == 100  # XP past the next level (not levelled up yet)


def test_at_the_last_level_the_bar_is_full_and_has_no_next_level():
    last = max(required_xp())
    assert oyun_sayfasi.xp_araligi(last, 999999) == {"simdi": 999999, "bas": required_xp()[last], "son": None,
                                                    "oran": 100}


def test_a_picture_is_the_games_own_only_if_it_is_a_copy_of_a_file_in_assets(tmp_path):
    own = os.path.join(TOP, "templates", "img", "motds", "MOTD_BkgdBlueCity.png")
    assert open(own, "rb").read() == open(os.path.join(TOP, "assets", "sol_assets_octdict", "assets", "game", "motds",
                                                       "MOTD_BkgdBlueCity.png"), "rb").read()
    assert oyun_sayfasi.oyunun_resmi_mi(own)
    assert not oyun_sayfasi.oyunun_resmi_mi(os.path.join(TOP, "templates", "img", "facebook.png"))
    drawn = tmp_path / "drawn.png"
    drawn.write_bytes(open(own, "rb").read() + b"\0")
    assert not oyun_sayfasi.oyunun_resmi_mi(str(drawn))
    assert not oyun_sayfasi.oyunun_resmi_mi(str(tmp_path / "missing.png"))


def pictures_of(page_html):
    """Every picture the page and its own stylesheet show: <img src>, <link rel=icon>, url(...) in styles."""
    found = re.findall(r'<img[^>]*\ssrc="([^"]+)"', page_html)
    found += re.findall(r'<link[^>]*rel="[^"]*icon[^"]*"[^>]*href="([^"]+)"', page_html)
    found += re.findall(r"url\(['\"]?([^'\")]+)['\"]?\)", page_html)
    for name in re.findall(r'href="css/(oyun|sayfa)\.css"', page_html):
        css = open(os.path.join(TOP, "templates", "css", name + ".css"), encoding="utf-8").read()
        found += [os.path.normpath(os.path.join("css", u)) for u in re.findall(r"url\(['\"]?([^'\")]+)['\"]?\)", css)]
    return found


@pytest.mark.parametrize("page", PAGES + ("/login.html", "/new.html", "/save-editor", "/friends.html", "/", "/releases.html"))
def test_the_game_pages_show_only_the_games_own_pictures(server, page):
    """The rule of the Turkish edition (CLAUDE.md): no picture made for the page, only the game's own files."""
    html = player_client(server).get(page).get_data(as_text=True)
    pictures = pictures_of(html)
    figure = "subay-pano" if page in ("/save-editor", "/releases.html") else "cavus"
    assert any(p.startswith("img/oyun/" + figure) for p in pictures)  # and the page's own <img>
    assert "img/avatars/2_PincusCP_100.png" in pictures or page != "/new.html"
    assert "img/oyun/cerceve.png" in pictures or page in PAGES  # the panels' frame, from sayfa.css
    assert not re.search(r"<svg|<canvas", html, re.I)
    own = game_picture_hashes()
    assert sum("/assets/images/ui/Episodes/" in p for p in pictures) >= 10  # the wall of the game's scenes
    for picture in pictures:
        if picture.startswith("/assets/"):  # the game's asset folder itself (empires-server.py /assets/ route)
            path = os.path.join(TOP, "assets", "sol_assets_octdict", "assets", picture[len("/assets/"):])
            assert os.path.isfile(path), picture
            continue
        path = os.path.join(TOP, "templates", picture.lstrip("/"))
        assert os.path.isfile(path), picture
        assert hashlib.sha1(open(path, "rb").read()).hexdigest() in own or taken_out_of_the_game(path), picture
    assert "facebook" not in html.lower()


def test_every_picture_taken_out_of_the_swfs_is_the_games_bitmap_as_it_is():
    folder = os.path.dirname(SOURCES)
    pictures = sorted([f for f in os.listdir(folder) if f.endswith(".png")] +
                      ["../avatars/" + f for f in os.listdir(os.path.join(folder, "..", "avatars")) if f != "blank.png"])
    assert pictures and sorted(json.load(open(SOURCES, encoding="utf-8"))) == pictures
    for picture in pictures:
        assert taken_out_of_the_game(os.path.join(folder, picture)), picture


@pytest.mark.parametrize("page", PAGES)
def test_the_header_shows_the_empire_its_level_and_xp(server, page):
    xp = required_xp()
    html = player_client(server, level=40, xp=xp[40] + 10, name="Anadolu").get(page).get_data(as_text=True)
    assert '<div class="imparatorluk" id="baslik-ad">Anadolu</div>' in html
    assert '<b id="baslik-seviye">40</b>' in html
    assert ">%d / %d XP<" % (xp[40] + 10, xp[41]) in html


@pytest.mark.parametrize("page", PAGES)
def test_the_page_keeps_what_the_client_and_the_scripts_call(server, page):
    """ExternalInterface calls of the client, and the elements js/empires.js and js/flash.js write into."""
    html = player_client(server).get(page).get_data(as_text=True)
    for function in ("getUserInfo", "getFriendData", "getAppFriendIds", "onGameLoaded"):
        assert "function %s(" % function in html
    for element in ("loading_message", "inner_progress_bar", "flash_enabler", "loading_game", "game_object"):
        assert 'id="%s"' % element in html
    assert "ZGame.109338.swf" in html


def test_a_new_player_without_a_save_gets_the_page_at_level_one(server):
    html = server.test_client().get("/home.html").get_data(as_text=True)
    assert "Yeni imparatorluk" in html and '<b id="baslik-seviye">1</b>' in html


def test_ruffle_is_pinned_to_the_version_the_emulator_tests():
    """turkce/araclar/emulator/oyun_ac.js runs the game with Ruffle 0.7.1; the page must load the same one."""
    page = open(os.path.join(TOP, "templates", "ruffle.html"), encoding="utf-8").read()
    assert re.findall(r'src="(https://unpkg\.com/@ruffle-rs/ruffle[^"]*)"', page) == [
        "https://unpkg.com/@ruffle-rs/ruffle@0.7.1/ruffle.js"]


def test_ruffle_gets_every_parameter_under_the_name_the_game_reads(server):
    """Ruffle reads `parameters` like a query string. GlobalEngine.parseFlashVars looks for serverTime: with white space
    in front of the name it is another parameter, and the game's clock (GlobalEngine.getTimer) starts in 1970."""
    page = server.test_client().get("/ruffle.html").get_data(as_text=True)
    [literal] = re.findall(r"parameters:\s*((?:'(?:[^'\\]|\\.|\\\n)*'[\s+]*)+)", page)
    text = "".join(re.findall(r"'((?:[^'\\]|\\.|\\\n)*)'", literal)).replace("\\\n", "")
    values = dict(urllib.parse.parse_qsl(text, keep_blank_values=True))
    assert set(values) == {"serverTime", "is_staging", "debugMode", "generateSchema", "sn_app_url", "app_url", "stats"}
    assert abs(float(values["serverTime"]) - time.time()) < 60
    assert values["app_url"] == "http://localhost/127.0.0.1"


def test_the_loading_screen_picture_is_one_of_the_games_own(monkeypatch):
    offered = []
    monkeypatch.setattr(empires_server.random, "choice", lambda items: offered.append(list(items)) or items[0])
    empires_server.get_motd()
    own = game_picture_hashes()
    assert offered[0] and all(
        hashlib.sha1(open(os.path.join(TOP, "templates", "img", "motds", m), "rb").read()).hexdigest() in own
        for m in offered[0])
    assert len(offered[0]) < len(empires_server.get_avail_motds())  # some of the listed ones are not the game's


def test_the_wall_shows_scenes_of_the_games_story_and_loading_folders_each_once():
    import random
    rows = oyun_sayfasi.sahne_duvari(random.Random(1))
    assert len(rows) == oyun_sayfasi.WALL_ROWS
    shown = sorted(u for row in rows for u in row)
    root = os.path.join(TOP, "assets", "sol_assets_octdict", "assets")
    expected = sorted("/assets/%s/%s" % (folder, name)
                      for folder in ("images/ui/Episodes", "game/motds")
                      for name in os.listdir(os.path.join(root, *folder.split("/"))) if name.endswith(".png")
                      and name not in ("MOTD_ChefVille.png", "MOTD_TheVille.png", "MOTD_BkgdBlueCity.png"))
    assert len(expected) > 70 and len(shown) == oyun_sayfasi.WALL_SCENES == 48
    assert len(set(shown)) == len(shown) and set(shown) <= set(expected)
    assert sorted(len(row) for row in rows) == [12, 12, 12, 12]


def test_the_wall_never_shows_other_games_adverts(monkeypatch):
    """MOTD_ChefVille and MOTD_TheVille are in the game's folder but advertise other Zynga games."""
    monkeypatch.setattr(oyun_sayfasi, "WALL_SCENES", 1000)  # every scene that may be picked
    shown = [u for row in oyun_sayfasi.sahne_duvari() for u in row]
    assert os.path.isfile(os.path.join(TOP, "assets", "sol_assets_octdict", "assets", "game", "motds",
                                       "MOTD_ChefVille.png"))
    assert len(shown) > 70 and not [u for u in shown if "ChefVille" in u or "TheVille" in u]
