"""PvP immunity (pvp_immunity.py), end to end through the AMF gateway.

Expected values come from the client (assets/ZGame.109338.swf) and from the XML read here with ElementTree:
- PVPManager.startImmunity: expTS = now + PVPImmunityBaseDurations[immunityTimeVariant] (variant 0 here), the
  player's uid pushed onto hIDs; PVPManager.init takes pvp.immunity unless it is an Array.
- PVPManager.canBuyImmunity / extendImmunity: only while immune with fewer than 7 (PVPImmunityNeighborSlots) in
  hIDs: cash -= PVPImmunityNeighborSlotPurchaseCost and Player.FAKE_PLAYER_ID "-1" pushed onto hIDs."""
import copy
import itertools
import os
import xml.etree.ElementTree as ET

import pytest

import logger
import pvp_immunity
from session_layer_test import INIT_USER, batch, new_save, stored

empires_server = __import__('empires-server')

HERE = os.path.dirname(__file__)
SETTINGS = next(ET.parse(os.path.join(HERE, "..", "assets", "29oct2012", "gameSettings_with_fixes.xml"))
                .getroot().iter("gamesettings"))
NOW = 1_800_000_000
UIDS = itertools.count(790_000_000_001)


@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    monkeypatch.setattr(logger.socketio, "emit", lambda *args, **kwargs: None)
    monkeypatch.setattr(empires_server.settings, "crash_log", False)
    monkeypatch.setattr(pvp_immunity.time, "time", lambda: NOW)


def immunity_save(server, immunity=None, cash=100):
    user_object = copy.deepcopy(INIT_USER)
    player = user_object["userInfo"]["player"]
    player["uid"], player["cash"] = next(UIDS), cash
    if immunity is not None:
        user_object["pvp"]["immunity"] = immunity
    client, sid = new_save(server, user_object=user_object, quests=[], fleets={}, battle=None, population=None)
    return client, sid, player["uid"]


def immunity(save):
    return save["user_object"]["pvp"]["immunity"]


def test_the_durations_and_the_price_come_from_the_xml():
    assert (SETTINGS.get("PVPImmunityBaseDurations"), SETTINGS.get("PVPImmunityNeighborSlotPurchaseCost"),
            SETTINGS.get("PVPImmunityNeighborSlots")) == ("18h,18h,12h,8h,4h", "3", "7")
    assert INIT_USER["immunityTimeVariant"] == 0 and INIT_USER["pvp"]["immunity"] == []


def test_starting_immunity_is_kept_after_a_reload(server):
    client, sid, uid = immunity_save(server)

    answers = batch(client, ("PVPService.immunityStart", []))

    assert answers[0]["errorType"] == 0
    assert immunity(stored(server, sid)) == {"expTS": NOW + 18 * 3600, "hIDs": [uid]}


def test_extending_immunity_costs_3_cash_and_adds_a_contributor(server):
    client, sid, uid = immunity_save(server, {"expTS": NOW + 600, "hIDs": [123]})

    batch(client, ("PVPService.immunityExtend", []))

    save = stored(server, sid)
    assert save["user_object"]["userInfo"]["player"]["cash"] == 100 - int(
        SETTINGS.get("PVPImmunityNeighborSlotPurchaseCost"))
    assert immunity(save) == {"expTS": NOW + 600, "hIDs": [123, "-1"]}


@pytest.mark.parametrize("state", [{"expTS": NOW, "hIDs": [123]},  # expired: isImmuneHelper needs expTS > now
                                   {"expTS": NOW + 600, "hIDs": [123] + ["-1"] * 6},  # 7 contributors
                                   []])  # never started
def test_immunity_cannot_be_extended_when_the_client_would_not_buy_it(server, state):
    client, sid, uid = immunity_save(server, copy.deepcopy(state))

    batch(client, ("PVPService.immunityExtend", []))

    save = stored(server, sid)
    assert save["user_object"]["userInfo"]["player"]["cash"] == 100
    assert immunity(save) in (state, {})
