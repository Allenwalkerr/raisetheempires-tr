"""PvP immunity (the shield of the Embassy, item IMM: quest Q1093 gives it at level 7, Q1095 places it).

The client keeps it in user_object.pvp.immunity, an object {expTS, hIDs} (PVPManager.init takes it unless it is an
Array; saves made before this keep the [] of the init template, which means "not immune"):
- PVPManager.startImmunity (TPVPImmunityStart, no parameters): expTS = now + getImmunityDuration(true), the
  immunityTimeVariant-th of PVPImmunityBaseDurations (the server sends variant 0: "18h"), and the player's uid is
  pushed onto hIDs (kept if there is one, else a new Array).
- PVPManager.extendImmunity (TPVPImmunityExtend, no parameters), only while immune with fewer than
  NUM_IMMUNITY_CONTRIBUTORS (7) in hIDs: cash -= PVPImmunityNeighborSlotPurchaseCost (3) and Player.FAKE_PLAYER_ID
  ("-1") is pushed onto hIDs. The extra time is not stored: when expTS passes, PVPManager.updateImmunity takes the
  first of hIDs and, while some are left, sets expTS = now + neighborImmunityDuration.
"""
import time

from flask import session

from game_settings import game_settings
from state_machine import parse_duration

FAKE_PLAYER_ID = "-1"  # Player.<cinit>
NUM_IMMUNITY_CONTRIBUTORS = 7  # PVPImmunityNeighborSlots


def _settings():
    return game_settings['settings']['gamesettings']


def _immunity():
    pvp = session['user_object'].setdefault("pvp", {})
    if not isinstance(pvp.get("immunity"), dict):
        pvp["immunity"] = {}
    return pvp["immunity"]


def base_duration():
    """PVPManager.getImmunityDuration(true): PVPImmunityBaseDurations[immunityTimeVariant], 0 past its end."""
    durations = _settings().get('-PVPImmunityBaseDurations', '18h,18h,12h,8h,4h').split(',')
    variant = int(session['user_object'].get("immunityTimeVariant") or 0)
    return int(parse_duration(durations[variant])) if variant < len(durations) else 0


def is_immune(immunity):
    """PVPManager.isImmuneHelper: expTS > now."""
    return bool(immunity.get("expTS")) and immunity["expTS"] > time.time()


def response():
    return {"errorType": 0, "userId": 1, "metadata": {"newPVE": 0}, "data": []}


def start_response():
    immunity = _immunity()
    immunity["expTS"] = time.time() + base_duration()
    immunity["hIDs"] = list(immunity.get("hIDs") or [])
    immunity["hIDs"].append(session['user_object']["userInfo"]["player"]["uid"])
    return response()


def extend_response():
    """PVPManager.canBuyImmunity (immune, fewer than 7 contributors) and extendImmunity."""
    immunity = _immunity()
    if is_immune(immunity) and len(immunity.get("hIDs") or []) < NUM_IMMUNITY_CONTRIBUTORS:
        session['user_object']["userInfo"]["player"]["cash"] -= int(
            _settings().get('-PVPImmunityNeighborSlotPurchaseCost', 3))
        immunity.setdefault("hIDs", []).append(FAKE_PLAYER_ID)
    return response()
