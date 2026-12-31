"""Bot raids (bot_raids.py) and what an invasion of the own island does (occupation.py).

Expected values come from the client (assets/ZGame.109338.swf) and from the XML read here with ElementTree:
- the energy: YieldHelper.getEnergyRequirement, PVPActionPenaltyEnergyMult times on objects with a
  GameItem.pillageType (GameSettingsInit.getPillageType: code, else referenceType, else type and subtype) that overlap
  the 5x5 square from the invasion's pos (TileUtil.tileOverlapCheck: touching edges do not overlap);
- the reward: PVPOccupationMarkerHomeComponent.onInvasionRepelHandled, <pvpRewards> manualDefend times
  AccelerationPillageMultiplier (1, 3 with a running Acceleration Center) + getRepelMultiplier (1, 2 with a finished
  MI6) - 1;
- the crew: PVPManager.completeSocialRepel, hIDs.length of the PVPFriendAssist crew (3) and no reward;
- the spot: PVPManager.isValidOccupationLocation (four corners unlocked, Player.expansionRectCheck: expansion cells
  of 8 tiles, 25 in a row on the 200 wide map) and getAreaImmunityRectangle (a 4x4 square around the 2x2 tower)."""
import copy
import itertools
import os
import sys
import types
import xml.etree.ElementTree as ET

import pytest

import battle_engine
import bot_empires
import bot_raids
import event_buildings
import init_settings
import occupation
import quest_trees
from battle_turn_test import app as battle_app, setup_invader
from flask import session
from session_layer_test import INIT_USER, batch, new_save, quiet, stored  # noqa: F401 (quiet is an autouse fixture)

XML = ET.parse(os.path.join(os.path.dirname(__file__), "..", "assets", "29oct2012",
                            "gameSettings_with_fixes.xml")).getroot()
SETTINGS = next(XML.iter("gamesettings"))
ITEMS = {i.get("code"): i for i in XML.find("items").findall("item")}
NOW = 1_800_000_000
HOUR, DAY = 3600, 86400
UIDS = itertools.count(893_000_000_001)
BOT = bot_empires.FIRST_UID + 4  # the fifth name: Çelik Kale
HOUSE, TREE, TOWER, MI6, ACCELERATION = "H16", "T56", "DT1", "DB06", "BB22"
DRYDOCK, AMITY = "Z14", "DB10"  # 3x3; 4x4 with an 8x8 protected area


@pytest.fixture(autouse=True)
def private_files(monkeypatch, tmp_path):
    monkeypatch.setattr(event_buildings, "_state_file", lambda: str(tmp_path / "event_buildings.json"))
    monkeypatch.setattr(quest_trees, "_spots_file", lambda: str(tmp_path / "quest_tree_spots.json"))
    monkeypatch.setattr(bot_empires, "STATE_PATH", str(tmp_path / "bot_empires.json"))


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    now = types.SimpleNamespace(now=NOW)
    now.time = lambda: now.now
    monkeypatch.setattr(bot_raids, "time", now)
    monkeypatch.setattr(occupation, "time", now)
    monkeypatch.setattr(bot_raids.pvp_immunity, "time", now)
    return now


@pytest.fixture
def raids_on(monkeypatch):
    monkeypatch.setattr(init_settings, "botraids", True)
    monkeypatch.setattr(init_settings, "raid_hours", None)


def thing(code, position, state="8", **values):
    return {"id": next(UIDS) % 1_000_000, "itemName": ITEMS[code].get("name"), "position": position + ",0",
            "referenceItem": None, "state": state, **values}


def invasion(pos, ts=NOW, uid=BOT, status=2):
    return {"ts": ts, "pillTS": ts, "status": status, "pos": pos, "size": 5, "chID": str(uid),
            "attacker_fleet": ["U01,,,,"]}


def raid_save(server, level=30, objects=None, last=NOW - 4 * HOUR, invaders=None, **user_values):
    """A save whose island has one house, at 56,56 in unlocked land."""
    user = copy.deepcopy(INIT_USER)
    user["userInfo"]["player"].update(uid=next(UIDS), level=level, energy=500)  # above energyMax: no refill
    user["userInfo"]["world"]["objects"] = [thing(HOUSE, "56,56")] if objects is None else objects
    user["pvp"]["invaders"].update(invaders or {})
    user["pvp"].update(user_values.pop("pvp", {}))
    user.update(user_values)
    raids = {} if last is None else {"bot_raids": {"last": last}}
    return new_save(server, user_object=user, quests=[], fleets={}, battle=None, population=None, **raids)


def login(client):
    [answer] = batch(client, ("UserService.initUser", [{}]))
    assert answer["errorType"] == 0
    return answer["data"]


def invaders(server, sid):
    return {k: v for k, v in stored(server, sid)["user_object"]["pvp"]["invaders"].items() if k != "pve"}


# when

def test_the_raids_are_off_until_turned_on(server, monkeypatch):
    assert init_settings.botraids is False
    client, sid = raid_save(server)

    user = login(client)

    assert invaders(server, sid) == {} and "globalPVPInfos" not in user
    monkeypatch.setattr(init_settings, "botraids", False)  # restored after the test
    monkeypatch.setattr(sys, "argv", ["empires-server.py", "--botraids"])
    init_settings.read_ops()
    assert init_settings.botraids is True


def test_the_first_login_with_the_raids_on_brings_none(server, raids_on):
    client, sid = raid_save(server, last=None)

    login(client)

    assert invaders(server, sid) == {} and stored(server, sid)["bot_raids"] == {"last": NOW}


def test_a_raid_comes_four_hours_after_the_last_one(server, raids_on, clock):
    assert SETTINGS.get("PVPPillageCooldown") == str(4 * HOUR)
    client, sid = raid_save(server, last=NOW - 4 * HOUR + 1)
    login(client)
    assert invaders(server, sid) == {}
    clock.now += 1

    user = login(client)

    [(key, invader)] = invaders(server, sid).items()
    # the house takes 56-57,56-57: the 5x5 square with it in the middle starts at 54,54
    assert (invader["pos"], invader["size"], invader["status"], invader["ts"]) == ("54,54", 5, 2, NOW + 1)
    assert key == "u" + invader["chID"] and 1 <= len(invader["attacker_fleet"]) <= 5
    assert all(code.split(",")[0] in ITEMS for code in invader["attacker_fleet"])
    # the client reads the invader's name and portrait here (PVPManager.init, updateGlobalPVPInfo)
    [info] = user["globalPVPInfos"]
    assert str(info["uid"]) == invader["chID"]
    assert info["snUser"]["name"] in bot_empires.NAMES and info["snUser"]["image"].startswith("img/avatars/")


def test_a_long_absence_brings_one_raid_and_the_next_waits_again(server, raids_on, clock):
    client, sid = raid_save(server, objects=[thing(HOUSE, "56,56"), thing(HOUSE, "50,50")], last=NOW - 30 * DAY)
    login(client)
    assert len(invaders(server, sid)) == 1
    clock.now += 4 * HOUR - 1
    login(client)
    assert len(invaders(server, sid)) == 1
    clock.now += 1
    login(client)
    assert sorted(i["pos"] for i in invaders(server, sid).values()) == ["48,48", "54,54"]


def test_a_clock_put_back_does_not_stop_the_raids_forever(server, raids_on):
    client, sid = raid_save(server, last=NOW + DAY)

    login(client)

    assert invaders(server, sid) == {} and stored(server, sid)["bot_raids"] == {"last": NOW}


@pytest.mark.parametrize("hours, waits", [("2", 2 * HOUR), ("1.5", 5400), ("0.1", HOUR), ("0", 4 * HOUR),
                                          ("-3", 4 * HOUR), ("nan", 4 * HOUR), ("inf", 4 * HOUR), ("iki", 4 * HOUR)])
def test_the_hours_between_raids_are_set_in_the_ini(monkeypatch, tmp_path, hours, waits):
    """Never more than one an hour; something that is no time leaves the game's own four hours."""
    monkeypatch.setattr(init_settings, "raid_hours", None)
    (tmp_path / "RaiseTheEmpires.ini").write_text("[Raids]\nhours = " + hours + "\n", encoding="utf-8")

    init_settings.read_features(str(tmp_path / "RaiseTheEmpires.ini"))

    assert bot_raids.interval() == waits


# whom

@pytest.mark.parametrize("values", [
    {"level": 7},  # GlobalPVPMinLevel 8
    {"globalPVPOptIn": False},  # the player's switch in the strangers window
    {"pvp": {"immunity": {"expTS": NOW + 1, "hIDs": []}}},  # the shield
], ids=["level", "opted out", "shield"])
def test_who_is_not_raided(server, raids_on, values):
    assert SETTINGS.get("GlobalPVPMinLevel") == "8"
    client, sid = raid_save(server, **values)

    login(client)

    assert invaders(server, sid) == {}


@pytest.mark.parametrize("values", [{"level": 8}, {"pvp": {"immunity": {"expTS": NOW, "hIDs": []}}}],
                         ids=["level 8", "shield over"])
def test_who_is_raided(server, raids_on, values):
    client, sid = raid_save(server, **values)

    login(client)

    assert len(invaders(server, sid)) == 1


@pytest.mark.parametrize("level, most", [(8, 1), (9, 1), (10, 2), (19, 2), (20, 3), (85, 3)])
def test_how_many_can_hold_the_island_follows_the_level(server, raids_on, clock, level, most):
    """<pvpOccupationLimits>: victimMinLevel 1: 1, 10: 2, 20 to 50: 3."""
    client, sid = raid_save(server, level=level, objects=[thing(HOUSE, p) for p in ("50,50", "56,50", "50,56", "56,56")])
    for _ in range(4):
        login(client)
        clock.now += 4 * HOUR

    held = invaders(server, sid)
    assert len(held) == most and len({i["pos"] for i in held.values()}) == most


# where

@pytest.mark.parametrize("objects, held, raided", [
    ([thing(TREE, "56,56", "0")], {}, False),  # no building
    ([thing(HOUSE, "46,56")], {}, False),  # 44-48: cell 5 of the row (40-47) is locked, 6 to 7 (48-63) are not
    ([thing(HOUSE, "50,56")], {}, True),  # 48-52
    ([thing(HOUSE, "61,56")], {}, True),  # 59-63
    ([thing(HOUSE, "62,56")], {}, False),  # 60-64
    ([thing(HOUSE, "56,69")], {}, True),  # rows 67-71: cell rows 6 to 8 (48-71) are unlocked
    ([thing(HOUSE, "56,70")], {}, False),  # rows 68-72
    ([thing(TOWER, "56,56", defenseTowerExpTS=NOW)], {}, False),  # a building that cannot be pillaged
    ([thing(HOUSE, "56,56")], {"u4242": invasion("58,54", uid=4242)}, False),  # shares column 58
    ([thing(HOUSE, "56,56")], {"u4242": invasion("59,54", uid=4242)}, True),  # next to it
    # the tower's square is one tile more than the tower on each side: 58-61 for a tower at 59
    ([thing(HOUSE, "56,56"), thing(TOWER, "59,56", defenseTowerExpTS=NOW + 1)], {}, False),
    ([thing(HOUSE, "56,56"), thing(TOWER, "60,56", defenseTowerExpTS=NOW + 1)], {}, True),
    ([thing(HOUSE, "56,56"), thing(TOWER, "59,56", defenseTowerExpTS=NOW)], {}, True),  # not active any more
    ([thing(HOUSE, "56,56"), thing(TOWER, "52,56", defenseTowerExpTS=NOW + 1)], {}, False),  # 51-54
    ([thing(HOUSE, "56,56"), thing(TOWER, "51,56", defenseTowerExpTS=NOW + 1)], {}, True),  # 50-53
    # the tower's square 60-63 is off the landing 54-58, but it touches the dock 58-60 that the landing covers
    ([thing(HOUSE, "56,56"), thing(DRYDOCK, "58,55"), thing(TOWER, "61,56", defenseTowerExpTS=NOW + 1)], {}, False),
    # Amity's square is two tiles more on each side, 58-65 for one at 60; it protects from builtState 22 on
    ([thing(HOUSE, "56,56"), thing(AMITY, "60,56", "22")], {}, False),
    ([thing(HOUSE, "56,56"), thing(AMITY, "61,56", "22")], {}, True),
    ([thing(HOUSE, "56,56"), thing(AMITY, "60,56", "21")], {}, True),
], ids=["no building", "locked west", "first unlocked", "last unlocked", "locked east", "last unlocked south", "locked south",
        "not pillageable", "beside another", "next to it",
        "under the tower", "off the tower", "idle tower", "tower west", "off the tower west", "protected dock",
        "Amity", "off Amity", "unfinished Amity"])
def test_where_the_invaders_land(server, raids_on, objects, held, raided):
    client, sid = raid_save(server, objects=objects, invaders=held)

    login(client)

    assert len(invaders(server, sid)) == len(held) + raided


def test_a_bot_that_is_already_here_does_not_come_again(server, raids_on, monkeypatch):
    only = [bot for bot in bot_empires.bots() if bot["uid"] == BOT]
    monkeypatch.setattr(bot_empires, "bots", lambda: only)
    held = {"u%d" % BOT: invasion("48,48")}
    client, sid = raid_save(server, invaders=held)

    login(client)

    assert invaders(server, sid) == held


# broken saves

@pytest.mark.parametrize("values", [
    {"invaders": {"u4242": {"status": 2}}}, {"invaders": {"u4242": dict(invasion("54,54"), pos="")}},
    {"objects": [thing(HOUSE, "56,56"), {"id": 7, "itemName": ITEMS[HOUSE].get("name")}]},
], ids=["no pos", "empty pos", "no position"])
def test_a_broken_entry_stops_neither_the_login_nor_the_work(server, raids_on, values):
    tree = thing(TREE, "50,50", "0")
    values = dict(values, objects=values.get("objects", [thing(HOUSE, "56,56")]) + [tree])
    client, sid = raid_save(server, **values)

    login(client)
    [answer] = batch(client, ("WorldService.performAction", ["setState", tree, [{"state": "1"}]]))

    assert answer["errorType"] == 0
    assert "54,54" in [i.get("pos") for i in invaders(server, sid).values()]


@pytest.mark.parametrize("change", [{"ts": None}, {"ts": NOW + 1}, {"pos": None}])
def test_an_invasion_of_a_bot_without_a_known_start_or_place_ends(server, raids_on, change):
    client, sid = raid_save(server, last=NOW, invaders={"u%d" % BOT: dict(invasion("54,54"), **change)})

    login(client)

    assert invaders(server, sid) == {}


@pytest.mark.parametrize("last", ["dün", None])
def test_a_broken_clock_of_the_raids_starts_again(server, raids_on, last):
    client, sid = raid_save(server, invaders={})
    with client.session_transaction() as save:
        save["bot_raids"] = {"last": last}

    login(client)

    assert stored(server, sid)["bot_raids"] == {"last": NOW}


# how long

def test_an_invasion_of_a_bot_ends_after_two_days(server, raids_on):
    assert SETTINGS.get("GlobalPVPInvasionDuration") == "2d"
    old, young, player = "u%d" % BOT, "u%d" % (BOT + 1), "u4242"
    client, sid = raid_save(server, last=NOW, invaders={
        old: invasion("54,54", NOW - 2 * DAY), young: invasion("48,48", NOW - 2 * DAY + 1),
        player: invasion("60,48", NOW - 9 * DAY)})

    user = login(client)

    assert set(invaders(server, sid)) == {young, player}
    assert [info["uid"] for info in user["globalPVPInfos"]] == [BOT + 1]


def test_turning_the_raids_off_lifts_the_invasions_of_the_bots_only(server, monkeypatch):
    monkeypatch.setattr(init_settings, "botraids", False)
    client, sid = raid_save(server, globalPVPInfos=[{"uid": BOT}], invaders={
        "u%d" % BOT: invasion("54,54"), "u4242": invasion("48,48")})

    user = login(client)

    assert set(invaders(server, sid)) == {"u4242"}
    assert "bot_raids" not in stored(server, sid) and "globalPVPInfos" not in user


# the energy

@pytest.mark.parametrize("position, status, energy", [
    ("50,50", 2, 2), ("54,54", 2, 2),  # first and last tile of the square
    ("55,54", 2, 1), ("54,55", 2, 1), ("49,50", 2, 1), ("50,49", 2, 1),
    ("52,52", 1, 1)])  # the attacker has not won: PVPManager.STATUS_OCCUPIED is 2
def test_work_on_occupied_land_costs_double(server, position, status, energy):
    """Cutting a tree (DefaultPropStateMachine 0 -> 1, energy -1)."""
    assert SETTINGS.get("PVPActionPenaltyEnergyMult") == "2"
    tree = thing(TREE, position, "0")
    client, sid = raid_save(server, objects=[tree], invaders={"u4242": invasion("50,50", status=status)})
    before = stored(server, sid)["user_object"]["userInfo"]["player"]["energy"]

    [answer] = batch(client, ("WorldService.performAction", ["setState", tree, [{"state": "1"}]]))

    assert answer["errorType"] == 0
    assert before - stored(server, sid)["user_object"]["userInfo"]["player"]["energy"] == energy


@pytest.mark.parametrize("code, pillaged", [
    ("R00", True),  # by its code
    ("F01", True),  # a farm: referenceType seed
    (HOUSE, True), (TREE, True),  # by type and subtype
    (TOWER, False), (MI6, False)])
def test_what_can_be_pillaged(code, pillaged):
    item = occupation.lookup_item_by_name(ITEMS[code].get("name"))
    assert occupation.is_pillageable(item) is pillaged


def test_only_spent_energy_of_pillageable_things_counts_double():
    """YieldHelper.getEnergyRequirement: an energyYield above 0 is given as it is; a tower has no pillageType."""
    from state_machine import do_state_rewards
    with battle_app.test_request_context():
        user = session["user_object"] = copy.deepcopy(INIT_USER)
        session["quests"] = []
        user["pvp"]["invaders"]["u4242"] = invasion("50,50", uid=4242)
        player = user["userInfo"]["player"]
        for code, energy, change in ((TREE, 3, 3), (TREE, -3, -6), (TOWER, -3, -3)):
            item, before = occupation.lookup_item_by_name(ITEMS[code].get("name")), player["energy"]
            do_state_rewards({"-energy": str(energy)}, None, {"newPVE": 0}, worked_on=(thing(code, "50,50"), item))
            assert player["energy"] - before == change


# beating them

MANUAL_DEFEND = next(r for r in XML.find("pvpRewards") if r.get("name") == "manualDefend").attrib


@pytest.mark.parametrize("objects, times", [
    ([], 1),
    ([thing(MI6, "40,40", "22")], 2), ([thing(MI6, "40,40", "21")], 1),  # DefaultDecoBuildableStateMachine builtState 22
    ([thing(ACCELERATION, "40,40", "10", lastUpdated=(NOW - 1799) * 1000, referenceItem="U01")], 3),  # 30 minutes
    ([thing(ACCELERATION, "40,40", "10", lastUpdated=(NOW - 1800) * 1000, referenceItem="U01")], 1),
    ([thing(ACCELERATION, "40,40", "9", lastUpdated=(NOW - 1800) * 1000, referenceItem="U01")], 3),  # 1 s of state 9
    ([thing(ACCELERATION, "40,40", "9", lastUpdated=NOW * 1000, referenceItem="U01")], 1),
    ([thing(ACCELERATION, "40,40", "10", lastUpdated=NOW * 1000, referenceItem=None)], 1),
    ([thing(ACCELERATION, "40,40", "8", lastUpdated=0, referenceItem=None)], 1),
    ([thing(MI6, "40,40", "22"),
      thing(ACCELERATION, "40,40", "10", lastUpdated=NOW * 1000, referenceItem="U01")], 4),
], ids=["plain", "MI6", "unfinished MI6", "acceleration", "acceleration over", "acceleration just started",
        "acceleration starting", "acceleration of nothing",
        "acceleration idle", "both"])
def test_beating_the_invaders_pays_the_reward_of_the_game_once(monkeypatch, objects, times):
    assert (MANUAL_DEFEND["coins"], MANUAL_DEFEND["oil"], MANUAL_DEFEND["wood"], MANUAL_DEFEND["nrare0"],
            MANUAL_DEFEND["nrare4"]) == ("1000", "10", "10", "1", "1")
    with battle_app.test_request_context():
        setup_invader(monkeypatch, ["U05"])
        user = session["user_object"]
        user["userInfo"]["world"]["objects"].extend(objects)
        user["pvp"]["invaders"]["u6709797546928099"] = invasion("50,50", uid=6709797546928099)
        resources = user["userInfo"]["world"]["resources"]
        before = dict(resources)

        for _ in range(2):  # the second time there is no invasion any more
            battle_engine.occupation.repelled("6709797546928099", {"newPVE": 0})

        gained = {name: amount - before[name] for name, amount in resources.items() if amount != before[name]}
        assert gained == {"coins": 1000 * times, "oil": 10 * times, "wood": 10 * times,
                          **{name: times for name in user["userInfo"]["world"]["resourceOrder"]}}
        assert "u6709797546928099" not in user["pvp"]["invaders"]


@pytest.mark.parametrize("params", [{"target": "FleetName"}, {"name": "FleetName"}], ids=["hit", "power"])
def test_the_battle_that_beats_the_invaders_pays(monkeypatch, params):
    with battle_app.test_request_context():
        setup_invader(monkeypatch, ["U05"])
        session["fleets"]["FleetName"]["invader"] = True
        session["fleets"]["FleetName"]["name"] = "FleetName"
        user = session["user_object"]
        user["pvp"]["invaders"]["u6709797546928099"] = invasion("50,50", uid=6709797546928099)
        wood = user["userInfo"]["world"]["resources"]["wood"]

        session["battle"] = ([100, 100], [0], [], battle_engine.BattleContext())
        battle_engine.handle_win([0], {"newPVE": 0}, params, [], [])

        assert user["userInfo"]["world"]["resources"]["wood"] == wood + 10
        assert "u6709797546928099" not in user["pvp"]["invaders"]


@pytest.mark.parametrize("helpers, lifted", [(["-1", 123, "-1"], True), (["-1", 123, None], False), (["-1", 123], False),
                                             (None, False)])
def test_a_full_crew_of_helpers_lifts_the_invasion_without_a_reward(server, helpers, lifted):
    assert len(next(t for t in XML.iter("crewTemplate") if t.get("crew") == "PVPFriendAssist")) == 3
    client, sid = raid_save(server, invaders={"u%d" % BOT: dict(invasion("54,54"), hIDs=helpers)})
    before = stored(server, sid)["user_object"]["userInfo"]["world"]["resources"]

    [answer] = batch(client, ("PVPService.completeSocialRepel", [str(BOT)]))

    assert answer["errorType"] == 0
    assert bool(invaders(server, sid)) is not lifted
    assert stored(server, sid)["user_object"]["userInfo"]["world"]["resources"] == before
