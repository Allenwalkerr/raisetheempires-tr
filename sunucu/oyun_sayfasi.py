"""The game page around the Flash client (templates/oyun_cerceve.html): the header's level and XP bar, and the rule
that the page shows only the game's own pictures.

Pictures: the page may use a picture only if it is byte for byte one of the game's own files in assets/ (the
client's asset folders). templates/img/motds holds 139 loading-screen pictures; 60 of them are such copies, the
others came with the upstream project and their origin is not known, so they are not shown (oyunun_resmi_mi).
"""
import functools
import hashlib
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
    level, xp = int(level), int(xp)
    required = {int(lv["-num"]): int(lv["-requiredXP"]) for lv in game_settings['settings']['levels']['level']}
    start = required.get(level, 0)
    end = required.get(level + 1)
    if end is None or end <= start:
        return {"simdi": xp, "bas": start, "son": None, "oran": 100}
    oran = (xp - start) / (end - start) * 100
    return {"simdi": xp, "bas": start, "son": end, "oran": round(max(0, min(oran, 100)), 1)}
