"""The game page around the Flash client (templates/oyun_cerceve.html): the header's level and XP bar, and the rule
that the page shows only the game's own pictures.

Pictures: the page may use a picture only if it is byte for byte one of the game's own files in assets/ (the
client's asset folders). templates/img/motds holds 139 loading-screen pictures; 60 of them are such copies, the
others came with the upstream project and their origin is not known, so they are not shown (oyunun_resmi_mi).
"""
import functools
import hashlib
import math
import os

from game_settings import game_settings


def _hash(path):
    with open(path, "rb") as f:
        return hashlib.sha1(f.read()).hexdigest()


@functools.lru_cache(maxsize=1)
def _game_picture_hashes():
    """SHA-1 of every picture under assets/ (the game's own files), read once."""
    from save_engine import base_path
    hashes = set()
    for folder, _, names in os.walk(os.path.join(base_path(), "assets")):
        for name in names:
            if name.lower().endswith((".png", ".jpg", ".jpeg", ".gif")):
                hashes.add(_hash(os.path.join(folder, name)))
    return frozenset(hashes)


def oyunun_resmi_mi(path):
    """True if the file at path is byte for byte one of the game's own pictures in assets/."""
    return os.path.isfile(path) and _hash(path) in _game_picture_hashes()


def xp_araligi(level, xp):
    """The header's XP bar: XP now, the level's start and the next level's requiredXP (gameSettings <levels>, the
    same table the client and state_machine level up by), and how full the bar is in % (0 to 100). At the last
    level the bar is full."""
    level, xp = int(level), int(xp) if math.isfinite(xp) else 0  # a wrong edit can leave Infinity or NaN
    required = {int(lv["-num"]): int(lv["-requiredXP"]) for lv in game_settings['settings']['levels']['level']}
    start = required.get(level, 0)
    end = required.get(level + 1)
    if end is None or end <= start:
        return {"simdi": xp, "bas": start, "son": None, "oran": 100}
    oran = (xp - start) / (end - start) * 100
    return {"simdi": xp, "bas": start, "son": end, "oran": round(max(0, min(oran, 100)), 1)}


# The wall of the game's scenes behind the game (oyun_cerceve.html .sahne-duvari): the game's story pictures
# (images/ui/Episodes) and its loading-screen pictures (game/motds), straight from the game's asset folder (the
# /assets/ route serves assets/sol_assets_octdict/assets). Left out: other Zynga games' adverts and the plain
# background picture.
SCENE_FOLDERS = ("images/ui/Episodes", "game/motds")
NOT_ON_THE_WALL = {"MOTD_ChefVille.png", "MOTD_TheVille.png", "MOTD_BkgdBlueCity.png"}
WALL_ROWS = 4
WALL_SCENES = 48  # of the 75: enough to fill the rows, light enough for the old Flash browser


def sahne_duvari(rng=None):
    """The wall's rows: WALL_ROWS lists of /assets/ addresses, WALL_SCENES of the scenes picked at random, each
    once (rng: a random.Random; a new pick each time the page opens)."""
    import random
    from save_engine import base_path
    root = os.path.join(base_path(), "assets", "sol_assets_octdict", "assets")
    scenes = []
    for folder in SCENE_FOLDERS:
        path = os.path.join(root, *folder.split("/"))
        if os.path.isdir(path):
            scenes += ["/assets/%s/%s" % (folder, name) for name in sorted(os.listdir(path))
                       if name.lower().endswith(".png") and name not in NOT_ON_THE_WALL]
    scenes = (rng or random.Random()).sample(scenes, min(WALL_SCENES, len(scenes)))
    return [scenes[i::WALL_ROWS] for i in range(WALL_ROWS)]
