"""Limited Edition Unit Factory (le_factory.py), end to end through the AMF gateway where the client sends calls.

Expected values come from the client (assets/ZGame.109338.swf), the XML read here with ElementTree, and the catalog
rule the project owner approved (it is OUR rule, not Zynga's data; see the docstring of le_factory.py), re-written
here from its description: the pool is rebuilt from the XML and the image files, then random.Random(week) picks.
- Player.loadObject -> LEUnitFactoryManager.init: player.lufCodes {"LUF1".."LUF4": unitCode}, player.lufEndDate,
  player.lufZRTData {unitCode: {"unitParts": {partCode: {"partIndex", "partCount"}}}} (getPartCodeForIndex /
  getPartCountForIndex, partIndex 0..3), player.lufCodesLevelUnlocked {unitCode: true};
- LEUnitFactoryManager.extendTime: now = serverTime / 1000; if now > lufEndDate then lufEndDate = now; cash -= 20;
  lufEndDate += 60 * 60 * 24 (TLEUnitFactoryExtendTime: performAction extendTime, third parameter null);
- LEUnitSlot.onUnlockLevelClicked takes unit.contractCost cash (unit cash * contractUnlockMultiple 4) and
  TLEUnitFactoryUnlockLevelGate sends unlockLevelGate with {unitCode}."""
import copy
import itertools
import os
import random
import sys
import xml.etree.ElementTree as ET
import zlib

import pytest

import bot_empires
import event_buildings
import init_settings
import le_factory
import logger
import quest_trees
from session_layer_test import INIT_USER, batch, new_save, stored

empires_server = __import__('empires-server')

HERE = os.path.dirname(__file__)
ASSETS = os.path.join(HERE, "..", "assets", "sol_assets_octdict", "assets")
XML = ET.parse(os.path.join(HERE, "..", "assets", "29oct2012", "gameSettings_with_fixes.xml")).getroot()
ITEMS = {i.get("code"): i for i in XML.find("items").findall("item")}
WEEK_SECONDS = 7 * 86400
T0 = 1_800_000_000.0  # its week is 2976 (1_800_000_000 // 604800)
WEEK0 = 2976
PARTS = ["L034", "L035", "L036", "L037", "L038", "L039", "L040", "L041"]
OBJECT_ID = 870001
UIDS = itertools.count(871_000_000_001)
POOL_SIZE = 297  # counted once from this XML and the assets with the rule below (the test recomputes it)


@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    monkeypatch.setattr(logger.socketio, "emit", lambda *args, **kwargs: None)
    monkeypatch.setattr(empires_server.settings, "crash_log", False)


@pytest.fixture(autouse=True)
def private_files(monkeypatch, tmp_path):
    monkeypatch.setattr(event_buildings, "_state_file", lambda: str(tmp_path / "event_buildings.json"))
    monkeypatch.setattr(quest_trees, "_spots_file", lambda: str(tmp_path / "quest_tree_spots.json"))
    monkeypatch.setattr(bot_empires, "STATE_PATH", str(tmp_path / "bot_empires.json"))


@pytest.fixture
def factory_on(monkeypatch):
    monkeypatch.setattr(init_settings, "lefactory", True)


def clock(monkeypatch, now):
    monkeypatch.setattr(le_factory, "_now", lambda: now)


def asset_exists(url):
    """A file under assets/sol_assets_octdict/assets, or for "x.swf/Symbol.png" a symbol name inside that swf."""
    relative = url.split("?")[0]
    if ".swf/" in relative:
        swf, symbol = relative.split(".swf/", 1)
        path = os.path.join(ASSETS, swf[len("assets/"):] + ".swf")
        if not os.path.exists(path):
            return False
        with open(path, "rb") as f:
            data = f.read()
        body = zlib.decompress(data[8:]) if data[:3] == b"CWS" else data
        return symbol.encode() in body
    return os.path.exists(os.path.join(ASSETS, relative[len("assets/"):]))


def expected_pool():
    """The rule of the docstring from the XML: LE_ army/air/navy units, no villain/mega/titan/weapon types, buyable,
    icon and map images present, sorted by code."""
    units = []
    for item in XML.find("items").findall("item"):
        unit = item.find("unit")
        if not item.get("name", "").startswith("LE_") or item.get("type") != "Buildable" \
                or item.get("subtype") not in ("army", "air", "navy") or item.get("buyable") == "false" \
                or unit is None:
            continue
        if any(t in unit.get("type", "") for t in ("villain", "mega", "titan", "weapon")):
            continue
        images = [i.get("url") for i in item.findall("image") if i.get("name") in ("icon", "sw")]
        if images and all(asset_exists(u) for u in images):
            units.append(item.get("code"))
    return sorted(units)


def expected_catalog(week):
    """random.Random(week): 4 units; for each 4 parts in partIndex order, count = randint(2, 4) + min(4, level // 15)."""
    rng = random.Random(week)
    catalog = []
    for code in rng.sample(expected_pool(), 4):
        bonus = min(4, int(ITEMS[code].findtext("requiredLevel", "0")) // 15)
        catalog.append((code, [(part, rng.randint(2, 4) + bonus) for part in rng.sample(PARTS, 4)]))
    return catalog


def factory_save(server, cash=100, state=None, uid=None):
    user_object = copy.deepcopy(INIT_USER)
    player = user_object["userInfo"]["player"]
    player["uid"], player["cash"] = uid or next(UIDS), cash  # the level stays: a high one rescales the shared neighbours
    if state is not None:
        player["leFactory"] = state
    return new_save(server, user_object=user_object, quests=[], fleets={}, battle=None, population=None)


def login(client):
    answers = batch(client, ("UserService.initUser", [{}]))
    assert answers[0]["errorType"] == 0
    return answers[0]["data"]


def action(step, params):
    """TLEUnitFactoryExtendTime / TLEUnitFactoryUnlockLevelGate: [step, the factory's save object, [m_params]]
    (signedWorldAction takes its parameters as ...rest, so m_params arrives in a list)."""
    return ("WorldService.performAction",
            [step, {"id": OBJECT_ID, "position": "30,30,0", "itemName": "LE Unit Factory 01"}, [params]])


def player_of(server, sid):
    return stored(server, sid)["user_object"]["userInfo"]["player"]


def test_the_flag_is_off_by_default_and_turned_on_by_its_option(monkeypatch):
    assert init_settings.lefactory is False
    monkeypatch.setattr(init_settings, "lefactory", False)  # restored after the test
    monkeypatch.setattr(sys, "argv", ["empires-server.py", "--lefactory"])
    init_settings.read_ops()
    assert init_settings.lefactory is True


def test_the_facts_the_module_relies_on_are_in_the_game_data():
    """The factory item and its experiment, the 8 parts, the pool, the unlock multiplier, from the XML."""
    factory = ITEMS["LEF1"]
    assert factory.get("name") == "LE Unit Factory 01" and factory.get("buyable") == "true"
    assert factory.find("requiredExperiment").attrib == {"name": "empire_le_factory", "variants": "3"}
    assert le_factory.EXPERIMENTS == {"empire_le_factory": 3}
    assert le_factory.PARTS == PARTS
    for code in PARTS:
        assert (ITEMS[code].get("subtype"), ITEMS[code].get("inventoryCap")) == ("leunitfactorypart", "25")
        assert ITEMS[code].find("cost").get("cash") == "2"
    assert XML.find("gamesettings").get("contractUnlockMultiple") == "4"
    assert len(expected_pool()) == POOL_SIZE
    assert le_factory.pool() == expected_pool()


def test_a_server_without_the_flag_changes_nothing_at_login(server, monkeypatch, login_clock):
    """The same save logs in twice, once with le_factory doing its work and once with it taken out of the login: with
    the flag off the two saves and the two answers are equal; and nothing of the factory is in them."""
    clock(monkeypatch, T0)
    runs = []
    for module_works in (True, False):
        if not module_works:
            monkeypatch.setattr(le_factory, "update_le_factory", lambda *args: None)
        client, sid = factory_save(server, uid=875_000_000_001)
        runs.append((login(client), stored(server, sid)))
    (data, save), (without_data, without_save) = runs

    def stable(user):  # the id of the player and the neighbours differ from login to login
        user = copy.deepcopy(user)
        user["userInfo"]["player"].pop("uid"), user.pop("neighbors")
        user.pop("leaderboards", None)  # in the answer only: scores by the ids of the player and the neighbours
        return user

    assert stable(data) == stable(without_data)
    assert stable(save["user_object"]) == stable(without_save["user_object"])
    player = data["userInfo"]["player"]
    assert (player["lufCodes"], player["lufEndDate"], player["lufZRTData"], player["lufCodesLevelUnlocked"]) \
        == (None, 0, None, None)
    assert "empire_le_factory" not in data["experiments"] and "leFactory" not in player


def test_extending_with_the_flag_off_is_ignored(server, monkeypatch):
    clock(monkeypatch, T0)
    client, sid = factory_save(server, cash=100)
    batch(client, action("extendTime", None), action("unlockLevelGate", {"unitCode": "US55"}))
    assert player_of(server, sid)["cash"] == 100 and "leFactory" not in player_of(server, sid)


def test_login_sends_the_catalog_of_the_week(server, factory_on, monkeypatch):
    """4 units in LUF1..LUF4, 4 different parts each with partIndex 0..3, the counts of the approved rule, the end of
    the week, and the experiment that makes the factory buyable."""
    clock(monkeypatch, T0)
    assert int(T0 // WEEK_SECONDS) == WEEK0
    client, sid = factory_save(server)

    data = login(client)

    player = data["userInfo"]["player"]
    catalog = expected_catalog(WEEK0)
    assert player["lufCodes"] == {"LUF%d" % (i + 1): code for i, (code, parts) in enumerate(catalog)}
    assert len(set(player["lufCodes"].values())) == 4
    assert set(player["lufZRTData"]) == set(player["lufCodes"].values())
    for code, parts in catalog:
        sent = player["lufZRTData"][code]["unitParts"]
        assert len(sent) == 4 and set(sent) <= set(PARTS)
        assert {i["partIndex"] for i in sent.values()} == {0, 1, 2, 3}
        assert [(part, sent[part]["partCount"]) for part in sorted(sent, key=lambda p: sent[p]["partIndex"])] == parts
        bonus = min(4, int(ITEMS[code].findtext("requiredLevel", "0")) // 15)
        assert all(2 + bonus <= count <= 4 + bonus for part, count in parts)
    assert player["lufEndDate"] == (WEEK0 + 1) * WEEK_SECONDS
    assert player["lufCodesLevelUnlocked"] == {}
    assert data["experiments"]["empire_le_factory"] == 3
    assert player_of(server, sid)["lufCodes"] == player["lufCodes"]  # and it is in the save


def test_the_catalog_is_the_same_all_week_and_changes_the_next_week(server, factory_on, monkeypatch):
    client, sid = factory_save(server)
    answers = []
    for now in (T0, T0 + 86400, (WEEK0 + 1) * WEEK_SECONDS - 1, (WEEK0 + 1) * WEEK_SECONDS, T0 + WEEK_SECONDS):
        clock(monkeypatch, now)
        answers.append(login(client)["userInfo"]["player"])

    in_week, next_week = answers[:3], answers[3:]
    assert all(a["lufCodes"] == in_week[0]["lufCodes"] and a["lufZRTData"] == in_week[0]["lufZRTData"]
               for a in in_week)
    assert next_week[0]["lufCodes"] == next_week[1]["lufCodes"]
    assert list(next_week[0]["lufCodes"].values()) == [c for c, parts in expected_catalog(WEEK0 + 1)]
    assert next_week[0]["lufCodes"] != in_week[0]["lufCodes"]
    assert next_week[0]["lufEndDate"] == (WEEK0 + 2) * WEEK_SECONDS


def test_extending_takes_20_cash_and_adds_a_day(server, factory_on, monkeypatch):
    """LEUnitFactoryManager.extendTime: cash -= 20, lufEndDate += 86400 (the end is still ahead of now)."""
    clock(monkeypatch, T0)
    client, sid = factory_save(server, cash=100)
    login(client)

    answers = batch(client, action("extendTime", None))

    assert answers[0]["errorType"] == 0 and answers[0]["data"]["id"] == OBJECT_ID
    player = player_of(server, sid)
    assert player["cash"] == 80
    assert player["leFactory"]["endDate"] == (WEEK0 + 1) * WEEK_SECONDS + 86400
    assert login(client)["userInfo"]["player"]["lufEndDate"] == (WEEK0 + 1) * WEEK_SECONDS + 86400  # kept all week
    assert player_of(server, sid)["cash"] == 80


def test_extending_an_end_that_is_over_starts_from_now(server, factory_on, monkeypatch):
    """extendTime: if now > lufEndDate then lufEndDate = now, then + 86400 (an end left over in the save)."""
    clock(monkeypatch, T0)
    client, sid = factory_save(server, cash=100, state={"week": WEEK0, "endDate": int(T0) - 5000, "unlocked": {}})

    batch(client, action("extendTime", None))

    assert player_of(server, sid)["leFactory"]["endDate"] == int(T0) + 86400
    assert player_of(server, sid)["cash"] == 80


def test_extending_without_20_cash_does_nothing(server, factory_on, monkeypatch):
    clock(monkeypatch, T0)
    client, sid = factory_save(server, cash=19)
    login(client)
    batch(client, action("extendTime", None))
    assert player_of(server, sid)["cash"] == 19
    assert player_of(server, sid)["leFactory"]["endDate"] == (WEEK0 + 1) * WEEK_SECONDS


def test_a_new_week_forgets_the_extension_and_unlocks(server, factory_on, monkeypatch):
    clock(monkeypatch, T0)
    client, sid = factory_save(server, cash=1000)
    login(client)
    unit = expected_catalog(WEEK0)[0][0]
    batch(client, action("extendTime", None), action("unlockLevelGate", {"unitCode": unit}))
    assert player_of(server, sid)["leFactory"]["unlocked"] == {unit: True}

    clock(monkeypatch, T0 + WEEK_SECONDS)
    player = login(client)["userInfo"]["player"]

    assert player["lufEndDate"] == (WEEK0 + 2) * WEEK_SECONDS and player["lufCodesLevelUnlocked"] == {}


def test_unlocking_a_level_gate_takes_the_contract_cost_once(server, factory_on, monkeypatch):
    """unit.contractCost = the unit's cash * 4 (UnitContractUnlockManager.unlockContractCost); the flag goes into the
    login answer (lufCodesLevelUnlocked)."""
    clock(monkeypatch, T0)
    client, sid = factory_save(server, cash=1000)
    login(client)
    unit = expected_catalog(WEEK0)[1][0]
    price = int(ITEMS[unit].find("cost").get("cash")) * 4
    assert price >= 8

    batch(client, action("unlockLevelGate", {"unitCode": unit}))
    batch(client, action("unlockLevelGate", {"unitCode": unit}))  # not twice

    assert player_of(server, sid)["cash"] == 1000 - price
    assert login(client)["userInfo"]["player"]["lufCodesLevelUnlocked"] == {unit: True}


def test_unlocking_a_unit_that_is_not_in_the_catalog_or_without_cash_does_nothing(server, factory_on, monkeypatch):
    clock(monkeypatch, T0)
    client, sid = factory_save(server, cash=1000)
    login(client)
    outsider = next(c for c in expected_pool() if c not in dict(expected_catalog(WEEK0)))
    batch(client, action("unlockLevelGate", {"unitCode": outsider}), action("unlockLevelGate", {}),
          action("unlockLevelGate", None))
    assert player_of(server, sid)["cash"] == 1000 and player_of(server, sid)["leFactory"]["unlocked"] == {}

    poor, poor_sid = factory_save(server, cash=1)
    login(poor)
    batch(poor, action("unlockLevelGate", {"unitCode": expected_catalog(WEEK0)[0][0]}))
    assert player_of(server, poor_sid)["cash"] == 1 and player_of(server, poor_sid)["leFactory"]["unlocked"] == {}


def factory_place_save(server, monkeypatch, cash=100, short=0):
    """A logged in save holding the parts of the first unit of the week (one part `short` of its count)."""
    clock(monkeypatch, T0)
    client, sid = factory_save(server, cash=cash)
    login(client)
    unit, parts = expected_catalog(WEEK0)[0]
    with client.session_transaction() as save:
        items = save["user_object"]["userInfo"]["player"]["inventory"]["items"]
        items.update({part: count for part, count in parts})
        items[parts[0][0]] -= short
    return client, sid, unit, parts


def place(unit, is_gift):
    """TDecorationPlace: [place, the object, [{isGift, ...}]]."""
    return ("WorldService.performAction",
            ["place", {"id": OBJECT_ID, "position": "40,40,0", "itemName": ITEMS[unit].get("name")},
             [{"isGift": is_gift, "isStorageWithdrawal": 0, "isInventoryWithdrawal": 0}]])


def test_a_unit_built_in_the_factory_takes_its_parts_and_no_cash(server, factory_on, monkeypatch):
    """LEUnitFactoryManager.onUnitPlaceSuccess -> deductParts: Player.removeInventoryItem(part, partCount) for each
    part; the placement (GMObjectPlace from startBuildPlacement) charges no cash. The server sees only "place"."""
    client, sid, unit, parts = factory_place_save(server, monkeypatch)

    answers = batch(client, place(unit, False))

    assert answers[0]["errorType"] == 0
    player = player_of(server, sid)
    assert not any(part in player["inventory"]["items"] for part, _ in parts)
    assert player["cash"] == 100


def test_a_unit_placed_without_all_its_parts_is_not_a_factory_build(server, factory_on, monkeypatch):
    """LEUnitPartsGather.canFinish needs every part: one short, it is an ordinary placement (its cash is charged)."""
    client, sid, unit, parts = factory_place_save(server, monkeypatch, short=1)

    batch(client, place(unit, False))

    player = player_of(server, sid)
    assert {part: player["inventory"]["items"].get(part, 0) for part, _ in parts} == \
        dict(parts, **{parts[0][0]: parts[0][1] - 1})
    assert player["cash"] == 100 - int(ITEMS[unit].find("cost").get("cash"))


def test_a_unit_placed_from_the_inventory_leaves_the_parts_alone(server, factory_on, monkeypatch):
    """isGift true: the unit comes out of the inventory, the parts stay."""
    client, sid, unit, parts = factory_place_save(server, monkeypatch)
    with client.session_transaction() as save:
        save["user_object"]["userInfo"]["player"]["inventory"]["items"][unit] = 1

    batch(client, place(unit, True))

    items = player_of(server, sid)["inventory"]["items"]
    assert unit not in items and {part: items[part] for part, _ in parts} == dict(parts)
