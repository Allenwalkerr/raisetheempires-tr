"""The leaderboards, checked against the client (assets/ZGame.109338.swf, read with turkce/araclar/abc.py) and the game
XML (assets/29oct2012/gameSettings_with_fixes.xml, read here with ElementTree, not through game_settings).

- LeaderboardManager.calcID: the id of a board is its type, or type-id.
- Leaderboard.addResults: results are {zid, value} in the order shown.
- LeaderboardManager.initFromData: world.leaderboard[id], bit 28 + n is set when reward n (order of the XML) is taken.
- Board.doCollectReward / TCollectLeaderBoard: {"id", "index", "cr"}; the reward can be taken at value >= its value.
- LeaderboardManager.onUnitKilled / onUnitHit: a kill counts with an attacker of the player; critical ones count as
  critical hits too. onUnitPowerUsed: a power that is not secondary. onResourceUpdated: only what is spent.
- LeaderboardScreen.tabs: 9 tabs.
"""
import copy
import os
import re
import xml.etree.ElementTree as ET

import pytest
from flask import Flask, session

import battle_engine
import battle_reward_test as fights
import event_buildings
import init_settings
import leaderboards
import quest_engine
import quest_trees
from session_layer_test import INIT_USER, batch, new_save, quiet, stored

app = Flask(__name__)
app.secret_key = 'test'

XML = os.path.join(os.path.dirname(__file__), "..", "assets", "29oct2012", "gameSettings_with_fixes.xml")
with open(XML, encoding="utf-8") as f:
    SETTINGS = f.read()
ROOT = ET.fromstring(SETTINGS)
XML_BOARDS = {b.get("type") + ("-" + b.get("id") if b.get("id") else ""): b
              for b in ROOT.find("leaderboards").findall("leaderboard")}
XP, KILLED, CRITS, COINS = "xp-week54", "unitsKilled-Week44", "criticalHits-Week55", "resource-Week53"
INFAMY, MANA, POWERS = "infamy-Week48", "elementZConsumed-Week42", "powerUpAddict-Week52"
KNIGHT, MASTERY, DOMINATION = "whiteKnightRepels-Week49", "campaignMastery-Week47", "dominationScoreGained-Week34"
WEEK = 7 * 24 * 3600
MONDAY = 1766966400  # 2025-12-29 00:00 UTC, a Monday


@pytest.fixture(autouse=True)
def own_files(monkeypatch, tmp_path):
    """A login writes these next to the server."""
    monkeypatch.setattr(event_buildings, "_state_file", lambda: str(tmp_path / "event_buildings.json"))
    monkeypatch.setattr(quest_trees, "_spots_file", lambda: str(tmp_path / "quest_tree_spots.json"))


def xml_rewards(board_id):
    return XML_BOARDS[board_id].findall("participation/reward")


def user_with(uid=7, neighbors=(), **player):
    user = copy.deepcopy(INIT_USER)
    user["userInfo"]["player"].update({"uid": uid, "inventory": {"items": {}}}, **player)
    user["userInfo"]["world"]["campaign"] = {"active": {}, "mastery": {}}
    user["neighbors"] = [{"uid": u, "level": level} for u, level in neighbors]
    return user


def save_with(uid, points=None, campaign=None):
    user = user_with(uid)
    user["userInfo"]["world"]["campaign"]["active"] = {m: {"status": n << 20, "fleets": []}
                                                       for m, n in (campaign or {}).items()}
    return {"user_object": user, "leaderboards": points or {}}


def points():
    return session.get("leaderboards", {})


def test_all_boards_of_the_game_but_domination_are_kept():
    assert set(leaderboards.BOARDS) == set(XML_BOARDS) - {DOMINATION}


# --- the results ----------------------------------------------------------------------------------------------------

def test_results_are_sorted_and_have_everyone_once():
    """The save of the player is a neighbor too (the server lists every save), another save has its own points, an
    ally with fewer points than 1 is left out and the player always has a line. -1 (Player.FAKE_PLAYER_ID, Steele) is
    no player."""
    with app.test_request_context():
        session["user_object"] = user_with(7, neighbors=[(7, 30), (8, 30), (9, 40), (-1, 90)])
        session["leaderboards"] = {XP: 20}
        found = leaderboards.results([save_with(7, {XP: 1}), save_with(8, {XP: 500}), save_with(9)])
        assert found[XP] == [{"zid": "8", "value": 500}, {"zid": "7", "value": 20}]
        assert found[KILLED] == [{"zid": "7", "value": 0}]


def test_an_ally_scores_by_level_between_60_and_100_percent_of_the_gold_reward():
    gold = int(xml_rewards(XP)[-1].get("value"))
    with app.test_request_context():
        session["user_object"] = user_with(7, neighbors=[(131, 85), (123, 90), (111, 17), (112, 3)])
        found = {e["zid"]: e["value"] for e in leaderboards.results([])[XP]}
        assert int(gold * 0.6) <= found["131"] <= gold and int(gold * 0.6) <= found["123"] <= gold
        assert int(gold * 0.6 * 17 / 85) <= found["111"] <= gold * 17 / 85
        assert "112" not in found  # below the requiredLevel 4 of the board
        assert found == {e["zid"]: e["value"] for e in leaderboards.results([])[XP]}


def test_the_shares_of_the_allies_go_from_60_to_100_percent():
    gold = int(xml_rewards(XP)[-1].get("value"))
    scores = [leaderboards.ally_score(uid, 90, XP) for uid in range(500)]
    assert gold * 0.6 <= min(scores) < gold * 0.62 and gold * 0.98 < max(scores) <= gold


def test_the_campaign_score_is_the_index_of_the_last_island_won():
    """C003 with 2 islands won: its second island. C000 done: its last. D001 is a map of the other campaign."""
    islands = {i.get("code"): [int(x.get("globalIslandIndex")) for x in i.findall("island")]
               for i in ROOT.find("items").findall("item") if i.get("type") == "IslandGroup"}
    save = save_with(8, campaign={"C000": len(islands["C000"]), "C003": 2, "D001": 1 + 1})
    assert leaderboards.save_score(save, "campaign") == islands["C003"][1] == 3
    assert leaderboards.save_score(save, "campaign2") == islands["D001"][1] == 1
    assert leaderboards.save_score(save_with(8), "campaign") == 0


def test_broken_points_of_another_save_do_not_break_the_board():
    save = save_with(8)
    for broken in (None, [], {XP: "5"}, {XP: None}, {XP: -3}):
        save["leaderboards"] = broken
        assert leaderboards.save_score(save, XP) == 0


def test_a_broken_campaign_of_another_save_scores_0():
    save = save_with(8)
    world = save["user_object"]["userInfo"]["world"]
    for broken in (None, [], {}, {"active": None}, {"active": [1]}, {"active": {"C003": None}},
                   {"active": {"C003": {"status": None}}}):
        world["campaign"] = broken
        assert leaderboards.save_score(save, "campaign") == 0
    world["campaign"] = {"active": {"C000": {"status": 99 << 20}}}  # more islands than C000 has: its last one
    [c000] = [i for i in ROOT.find("items").findall("item") if i.get("code") == "C000"]
    assert leaderboards.save_score(save, "campaign") == int(c000.findall("island")[-1].get("globalIslandIndex"))


# --- the points -----------------------------------------------------------------------------------------------------

def test_changes_of_a_call_count():
    with app.test_request_context():
        user = session["user_object"] = user_with(xp=100, socialXpBad=10, mana={"value": 9})
        user["userInfo"]["world"]["resources"] = {"coins": 1000, "oil": 50}
        before = leaderboards.totals()
        user["userInfo"]["player"].update(xp=130, socialXpBad=12, mana={"value": 5})
        user["userInfo"]["world"]["resources"].update(coins=400, oil=10)
        leaderboards.count_changes(before)
        assert points() == {XP: 30, INFAMY: 2, MANA: 4, COINS: 600}  # oil is not the metric of a board

        before = leaderboards.totals()  # the other way nothing counts
        user["userInfo"]["player"].update(xp=1, socialXpBad=1, mana={"value": 15})
        user["userInfo"]["world"]["resources"].update(coins=9000)
        leaderboards.count_changes(before)
        assert points() == {XP: 30, INFAMY: 2, MANA: 4, COINS: 600}


def test_a_coin_reward_in_the_same_call_does_not_hide_what_was_spent():
    """onResourceUpdated comes for each change: 500 spent count, the 1000 of the quest it completes do not."""
    with app.test_request_context():
        user = session["user_object"] = user_with()
        session["quests"] = []
        resources = user["userInfo"]["world"]["resources"]
        resources["coins"] = 2000
        for expected in (500, 1000):  # the reward of one call is not taken for one of the next
            before = leaderboards.totals()
            resources["coins"] -= 500
            if expected == 500:
                quest_engine.do_rewards("Quest", {"_type": "coins", "_count": "1000"}, {})
            leaderboards.count_changes(before)
            assert points() == {COINS: expected}


@pytest.mark.parametrize("roll, left, expected", [
    (0.5, 5, {KILLED: 1}),             # direct hit, destroyed
    (0.9, 5, {KILLED: 1, CRITS: 1}),   # critical (from 0.75, see battle_reward_test), destroyed
    (0.9, 30, {CRITS: 1}),             # critical, ceil(1.5 * 16.3) = 25 of 30
    (0.5, 30, {}),
])
def test_kills_and_critical_hits_of_the_player_count(monkeypatch, roll, left, expected):
    with app.test_request_context():
        fights.setup(monkeypatch, ["U05"], ["U01", "U01"],
                     battle=([100], [left, 30], [], battle_engine.BattleContext()))
        fights.fixed_rolls(monkeypatch, roll)
        fights.count_reward_rolls(monkeypatch)
        answer = battle_engine.battle_complete_response(dict(fights.PARAMS, id=[0, 0]))
        assert (answer["data"]["es"] == 0) == (KILLED in expected)
        assert points() == expected


def test_kills_and_critical_hits_of_the_enemy_do_not_count(monkeypatch):
    with app.test_request_context():
        fights.setup(monkeypatch, ["U01"], ["U05"], battle=([5], [100], [], battle_engine.BattleContext()))
        fights.fixed_rolls(monkeypatch, 0.9)
        fights.count_reward_rolls(monkeypatch)
        assert battle_engine.battle_complete_response(dict(fights.PARAMS))["data"]["ps"] == 0
        assert points() == {}


@pytest.mark.parametrize("weapon", [True, False])
def test_the_power_of_an_ally_counts_if_it_has_a_weapon(monkeypatch, weapon):
    """BattleConsumable.createEffect: with a diweapon or dotweapon ApplyWeaponToFleet, which sends UNIT_POWER_USED,
    without one AddToFleet, which does not. N04 is an air strike, N74 a stun without a weapon."""
    code = "N04" if weapon else "N74"
    [power] = [i.find("consumable") for i in ROOT.find("items").findall("item") if i.get("code") == code]
    assert bool(power.get("diweapon") or power.get("dotweapon")) == weapon
    monkeypatch.setattr(battle_engine, "lookup_items_by_type_and_subtype",
                        lambda *args: [battle_engine.lookup_item_by_code(code)])
    for params in ({"name": "-1", "code": "A0A"}, {"name": "fleet3_1", "code": code}):
        with app.test_request_context():
            fights.setup(monkeypatch, ["U05"], ["U01", "U01"], level=80,
                         battle=([100], [30, 30], [], battle_engine.BattleContext()))
            fights.player()["tutorialProgress"] = ""
            fights.player()["inventory"]["items"][code] = 1
            fights.fixed_rolls(monkeypatch, 0.5)
            fights.count_reward_rolls(monkeypatch)
            battle_engine.assign_consumable_response(dict(fights.PARAMS, id=0, ch=0, level=0, **params))
            assert points() == ({POWERS: 1} if weapon else {}), params


def test_a_power_counts_but_not_its_kill(monkeypatch):
    with app.test_request_context():
        fights.setup(monkeypatch, ["U05"], ["U01", "U01"],
                     battle=([100], [5, 30], [], battle_engine.BattleContext()))
        fights.fixed_rolls(monkeypatch, 0.5)
        fights.count_reward_rolls(monkeypatch)
        fights.player()["inventory"]["items"]["N04"] = 1
        battle_engine.assign_consumable_response(
            dict(fights.PARAMS, id=0, ch=0, level=0, name="fleet3_1", code="N04"))
        assert session["battle"][1][0] == 0
        assert points() == {POWERS: 1}


def test_a_secondary_ability_of_a_unit_is_no_power(monkeypatch):
    secondary = next(i.get("code") for i in ROOT.find("items").findall("item")
                     if i.find("consumable") is not None and i.find("consumable").get("secondary") == "1"
                     and i.find("consumable").get("target") == "enemy" and i.find("consumable").get("type") is None)
    with app.test_request_context():
        fights.setup(monkeypatch, ["U05"], ["U01"], battle=([100], [30], [], battle_engine.BattleContext()))
        fights.fixed_rolls(monkeypatch, 0.5)
        fights.count_reward_rolls(monkeypatch)
        battle_engine.assign_consumable_response(
            dict(fights.PARAMS, id=0, ch=0, level=0, name="fleet3_1", code=secondary))
        assert points() == {}


def test_repelling_the_invader_of_a_neighbor_counts(monkeypatch):
    save = save_with(8)
    save["user_object"]["pvp"] = {"invaders": {"u55": {}}}
    monkeypatch.setattr(battle_engine, "get_saves", lambda: [save])
    monkeypatch.setattr(battle_engine, "store_session", lambda s: None)
    monkeypatch.setattr(battle_engine, "get_zid", lambda: 7)
    with app.test_request_context():
        battle_engine.neighbor_repelled({"uid": 55, "invaded_uid": 8})
        assert points() == {KNIGHT: 1}


def test_the_highest_survival_wave_counts():
    with app.test_request_context():
        for wave in (3, 5, 2):
            leaderboards.survival_won(wave)
        assert points() == {"survival3": 5}


@pytest.mark.parametrize("params", [{"target": "FleetName"}, {"target": "fleet2_1", "name": "FleetName"}],
                         ids=["unit", "power"])
def test_winning_a_survival_wave_counts(monkeypatch, params):
    with app.test_request_context():
        fights.setup(monkeypatch, ["U05"], ["U01"], battle=([100], [5], [], battle_engine.BattleContext()))
        session["fleets"]["FleetName"] = {"status": 4096, "playerLevel": 4, "name": "FleetName", "invader": True}
        monkeypatch.setattr(battle_engine, "get_current_island", lambda params: (None, None, None))
        battle_engine.handle_win([0], {"newPVE": 0}, params, [], [])
        assert points() == {"survival3": 4}


def test_a_mastery_token_counts(monkeypatch):
    """The token comes when the last island of a map reaches the next mastery: C000 has 2 islands, both won once more."""
    with app.test_request_context():
        user = fights.setup(monkeypatch, ["U05"], ["U01"], battle=(
            [100], [5], [], battle_engine.BattleContext(map_name="C000", island=1, replaying=True)))
        fights.campaign(user, {"C000": 2})
        user["userInfo"]["world"]["campaign"]["mastery"] = {"C000": 0b0001}
        fights.fixed_rolls(monkeypatch, 0.5)
        fights.count_reward_rolls(monkeypatch)
        battle_engine.battle_complete_response(dict(fights.PARAMS, id=[0, 0], map="C000", index=1))
        assert fights.player()["inventory"]["items"]["VTK"] == 1
        assert points()[MASTERY] == 1


# --- the rewards ----------------------------------------------------------------------------------------------------

def test_a_reward_is_given_once_and_only_when_earned():
    bronze, silver, _ = xml_rewards(XP)
    with app.test_request_context():
        user = session["user_object"] = user_with(level=30)
        session["quests"] = []
        items = user["userInfo"]["player"]["inventory"]["items"]
        taken = lambda: user["userInfo"]["world"].get("leaderboard") or {}
        collect = lambda index: leaderboards.collect_response({"id": XP, "index": index, "cr": 0})

        session["leaderboards"] = {XP: int(bronze.get("value")) - 1}
        assert collect(0)["errorType"] == 0 and items == {} and not taken()

        session["leaderboards"] = {XP: int(bronze.get("value"))}
        for _ in range(2):
            collect(0)
            collect(1)  # not earned yet
            assert items == {bronze.get("item"): int(bronze.get("count"))} and taken() == {XP: 1 << 28}

        session["leaderboards"] = {XP: int(silver.get("value"))}
        collect(1)
        assert items[silver.get("item")] == 1 and taken() == {XP: 0b11 << 28}


@pytest.mark.parametrize("params", [{"id": XP, "index": 3}, {"id": XP, "index": -1}, {"id": "campaign", "index": 0},
                                    {"id": "no-such", "index": 0}, {"id": DOMINATION, "index": 0}])
def test_a_reward_that_does_not_exist_gives_nothing(params):
    with app.test_request_context():
        user = session["user_object"] = user_with()
        session["leaderboards"] = {i: 10 ** 9 for i in XML_BOARDS}
        leaderboards.collect_response(params)
        assert user["userInfo"]["player"]["inventory"]["items"] == {}


# --- the boards shown -----------------------------------------------------------------------------------------------

def shown(now):
    boards = ET.fromstring(leaderboards.patch_settings_xml(SETTINGS, now)).find("leaderboards")
    return [b.get("type") + ("-" + b.get("id") if b.get("id") else "") for b in boards]


def test_the_window_gets_9_boards_that_change_each_monday():
    weeks = [shown(MONDAY + i * WEEK) for i in range(3)]
    for boards in weeks:
        assert len(boards) == 9 and DOMINATION not in boards
        assert boards[:3] == ["campaign", "campaign2", "survival3"]
        assert boards == [i for i in XML_BOARDS if i in boards]
    hidden = [set(XML_BOARDS) - {DOMINATION} - set(boards) for boards in weeks]
    assert set.union(*hidden) == set(XML_BOARDS) - {DOMINATION, "campaign", "campaign2", "survival3"}
    assert sum(len(h) for h in hidden) == 9  # each timed board rests one week of three
    assert shown(MONDAY + WEEK - 1) == weeks[0] and shown(MONDAY - 1) != weeks[0]


def test_only_the_boards_are_taken_out_of_the_settings():
    patched = leaderboards.patch_settings_xml(SETTINGS, MONDAY)
    cut = lambda text: re.sub(r"<leaderboards>.*</leaderboards>", "", text, flags=re.S)
    assert cut(patched) == cut(SETTINGS)
    assert leaderboards.patch_settings_xml("<settings/>") == "<settings/>"


# --- through the server ---------------------------------------------------------------------------------------------

def test_login_window_and_reward_through_the_server(server):
    user = user_with(level=30)
    client, sid = new_save(server, user_object=user, quests=[], save_version=__import__("empires-server").version,
                           leaderboards={XP: 600})
    login, window, reward = batch(client, ("UserService.initUser", ["", 0]),
                                  ("UserService.getLeaderboards", [{"ids": [XP, "campaign"]}]),
                                  ("UserService.collectLeaderboards", [{"id": XP, "index": 0, "cr": 0}]))
    assert [a["errorType"] for a in (login, window, reward)] == [0, 0, 0]
    zid = str(login["data"]["userInfo"]["player"]["uid"])
    assert login["data"]["leaderboardsVariant"] == 2  # LeaderboardManager.LEADERBOARDS_EXPERIMENT_ACTIVE
    assert {"zid": zid, "value": 600} in login["data"]["leaderboards"][XP]
    assert set(window["data"]) == {XP, "campaign"} and {"zid": zid, "value": 600} in window["data"][XP]
    save = stored(server, sid)
    assert save["user_object"]["userInfo"]["world"]["leaderboard"] == {XP: 1 << 28}
    assert save["leaderboards"] == {XP: 600}  # neither the login nor the reward gives points
    assert "leaderboards" not in save["user_object"]  # the results are not kept


def test_a_reward_stays_taken_after_the_next_login(server):
    client, sid = new_save(server, user_object=user_with(level=30), quests=[],
                           save_version=__import__("empires-server").version, leaderboards={XP: 600})
    take = ("UserService.collectLeaderboards", [{"id": XP, "index": 0, "cr": 0}])
    login = ("UserService.initUser", ["", 0])
    batch(client, login, take)
    second = batch(client, login, take)[0]["data"]
    save = stored(server, sid)["user_object"]["userInfo"]
    assert second["userInfo"]["world"]["leaderboard"] == save["world"]["leaderboard"] == {XP: 1 << 28}
    assert save["player"]["inventory"]["items"][xml_rewards(XP)[0].get("item")] == 1


def test_a_call_that_costs_coins_counts_and_a_failed_one_does_not(server, monkeypatch):
    empires_server = __import__("empires-server")
    client, sid = new_save(server, user_object=user_with(), quests=[], save_version=empires_server.version)

    def spend(fail):
        session["user_object"]["userInfo"]["world"]["resources"]["coins"] -= 70
        if fail:
            raise ValueError("on purpose")
        return {"errorType": 0, "userId": 1, "metadata": {}, "data": []}
    monkeypatch.setattr(empires_server, "use_item_response", spend)
    assert batch(client, ("UserService.useItem", [False]))[0]["errorType"] == 0
    assert batch(client, ("UserService.useItem", [True]))[0]["errorType"] != 0
    assert stored(server, sid)["leaderboards"] == {COINS: 70}


def test_what_changes_at_login_does_not_count(server, monkeypatch):
    client, sid = new_save(server, user_object=user_with(xp=5), quests=[],
                           save_version=__import__("empires-server").version)

    def gift(user):
        user["userInfo"]["player"]["xp"] += 40
    monkeypatch.setattr(leaderboards, "update_leaderboards", gift)
    assert batch(client, ("UserService.initUser", ["", 0]))[0]["errorType"] == 0
    save = stored(server, sid)
    assert save["user_object"]["userInfo"]["player"]["xp"] == 45 and not save.get("leaderboards")


@pytest.mark.parametrize("path", ["/gameSettings.xml", "/127.0.0.1gameSettings.xml"])
def test_the_settings_the_server_sends_have_9_boards(server, path):
    served = ET.fromstring(server.test_client().get(path).get_data())
    assert len(served.find("leaderboards").findall("leaderboard")) == 9


def test_turned_off_nothing_is_kept_or_sent(server, monkeypatch):
    monkeypatch.setattr(init_settings, "leaderboards", False)
    client, sid = new_save(server, user_object=user_with(level=30), quests=[],
                           save_version=__import__("empires-server").version, leaderboards={XP: 600})
    login, window, _ = batch(client, ("UserService.initUser", ["", 0]), ("UserService.getLeaderboards", [{"ids": [XP]}]),
                             ("UserService.collectLeaderboards", [{"id": XP, "index": 0, "cr": 0}]))
    assert login["data"]["leaderboardsVariant"] == 0 and "leaderboards" not in login["data"]
    assert window["data"] == {}
    save = stored(server, sid)
    assert save["leaderboards"] == {XP: 600}  # kept for when it is turned on again
    assert not save["user_object"]["userInfo"]["world"].get("leaderboard")
