"""Defense Tower (defense_tower.py), end to end through the AMF gateway where the client sends calls.

Expected values come from the client (assets/ZGame.109338.swf) and from the XML read here with ElementTree:
- TDefenseTowerTimeExtend.<init>/perform: performAction step "defenseTimeExtend", third parameter {buy: 1 | 0};
- DefenseTowerDialogState.updateState: expTS = (now if not active else expTS) + extensionSeconds, where
  extensionSeconds is the extensionTime of the item named by the tower's <extensionTimeInfo> (GameItem
  extensionTimeItem / extensionTimeSeconds); the tower is active while expTS > now (isActive);
- DefenseTowerDialogState.<init>: the tower reads defenseTowerExpTS from its world object;
- DefenseTowerImmunityExtend.onHireClicked (use: one B48 out of the inventory) and onBuyClicked -> Player.buyItem
  (buy: the item's cash from the player's cash, no inventory change); createCards offers the buy button only while
  ceil(remaining / seconds) is below extensionTimeInfo's maxSlots;
- Quests Q130D / Q130E: activateExperimentNeeded / activateExperimentVariants, level, DT1 / DT2 as reward."""
import copy
import itertools
import os
import sys
import types
import xml.etree.ElementTree as ET

import pytest

import bot_empires
import defense_tower
import event_buildings
import init_settings
import logger
import quest_engine
import quest_trees
from session_layer_test import INIT_USER, batch, new_save, stored

empires_server = __import__('empires-server')

HERE = os.path.dirname(__file__)
XML = ET.parse(os.path.join(HERE, "..", "assets", "29oct2012", "gameSettings_with_fixes.xml")).getroot()
QUESTS = ET.parse(os.path.join(HERE, "..", "assets", "29oct2012", "questSettings_with_fixes.xml")).getroot()
ITEMS = {i.get("code"): i for i in XML.find("items").findall("item")}
QUEST = {q.get("name"): q for q in QUESTS.iter("quest")}
NOW = 1_800_000_000  # seconds
EIGHT_HOURS = 8 * 3600  # B48's <extensionTime>8h</extensionTime>
SLOTS = {"DT1": 3, "DT2": 4, "DT3": 4}  # <extensionTimeInfo item="B48" maxSlots=...>
TOWER_ID = 881001
UIDS = itertools.count(891_000_000_001)


@pytest.fixture(autouse=True)
def neighbor_levels():
    """A login sets the level of the two admin neighbours to the player's level + 5 on the shared ally dicts
    (empires-server.py, init_user); put the levels back so test_init_user does not depend on the order of the files."""
    infos = [ally["info"] for ally in empires_server.allies.values() if ally["info"]]
    levels = [(info, info.get("level")) for info in infos]
    yield
    for info, level in levels:
        info["level"] = level


@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    monkeypatch.setattr(logger.socketio, "emit", lambda *args, **kwargs: None)
    monkeypatch.setattr(empires_server.settings, "crash_log", False)


@pytest.fixture(autouse=True)
def private_files(monkeypatch, tmp_path):
    """A login writes the files of the event, quest tree and bot modules next to the server: keep them in tmp_path."""
    monkeypatch.setattr(event_buildings, "_state_file", lambda: str(tmp_path / "event_buildings.json"))
    monkeypatch.setattr(quest_trees, "_spots_file", lambda: str(tmp_path / "quest_tree_spots.json"))
    monkeypatch.setattr(bot_empires, "STATE_PATH", str(tmp_path / "bot_empires.json"))


@pytest.fixture
def tower_on(monkeypatch):
    monkeypatch.setattr(init_settings, "defensetower", True)


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    monkeypatch.setattr(defense_tower, "time", types.SimpleNamespace(time=lambda: NOW))


def tower_object(code="DT1", expires=None, object_id=TOWER_ID):
    tower = {"id": object_id, "itemName": ITEMS[code].get("name"), "position": "30,30,0", "referenceItem": None,
             "state": "8"}  # DefaultDefenseTowerStateMachine state 8: idle, className DefenseTowerDialog
    if expires is not None:
        tower["defenseTowerExpTS"] = expires
    return tower


def tower_save(server, level=30, items=None, cash=100, objects=(), quests=(), uid=None):
    user_object = copy.deepcopy(INIT_USER)
    player = user_object["userInfo"]["player"]
    player["uid"], player["level"], player["cash"] = uid or next(UIDS), level, cash
    player["inventory"] = {"items": dict(items or {})}
    user_object["userInfo"]["world"]["objects"].extend(copy.deepcopy(list(objects)))
    return new_save(server, user_object=user_object, quests=list(quests), fleets={}, battle=None, population=None)


def login(client):
    answers = batch(client, ("UserService.initUser", [{}]))
    assert answers[0]["errorType"] == 0
    return answers[0]["data"]


def extend(buy, object_id=TOWER_ID):
    """TDefenseTowerTimeExtend: [step, the tower's save object, [{buy}]] (signedWorldAction takes its parameters as
    ...rest, so m_params arrives in a list)."""
    return ("WorldService.performAction",
            ["defenseTimeExtend", {"id": object_id, "position": "30,30,0", "itemName": "x"}, [{"buy": buy}]])


def player_of(save):
    return save["user_object"]["userInfo"]["player"]


def tower_of(save, object_id=TOWER_ID):
    return next(o for o in save["user_object"]["userInfo"]["world"]["objects"] if o["id"] == object_id)


def quest_of(save, name):
    return next((q for q in save["quests"] if q["name"] == name), None)


def test_the_flag_is_off_by_default_and_turned_on_by_its_option(monkeypatch):
    assert init_settings.defensetower is False
    monkeypatch.setattr(init_settings, "defensetower", False)  # restored after the test
    monkeypatch.setattr(sys, "argv", ["empires-server.py", "--defensetower"])
    init_settings.read_ops()
    assert init_settings.defensetower is True


def test_the_facts_the_module_relies_on_are_in_the_game_data():
    """Towers, their slots, the energy drink, the quests and the experiments, from the XML."""
    for code, slots in SLOTS.items():
        tower = ITEMS[code]
        assert tower.get("area_immunity") == "true"
        assert tower.find("extensionTimeInfo").attrib == {"item": "B48", "maxSlots": str(slots)}
    assert [ITEMS[c].get("buyable") for c in ("DT1", "DT2", "DT3")] == ["false", "false", "true"]
    drink = ITEMS["B48"]
    assert (drink.findtext("extensionTime"), drink.find("cost").attrib) == ("8h", {"cash": "5"})
    assert drink.findtext("extensionTime") == "%dh" % (EIGHT_HOURS // 3600)
    # DT3 is sold for real money (Store: a directPay item has the USD button, not the buy button of its cost)
    assert ITEMS["DT3"].find("directPay") is not None and ITEMS["DT3"].find("directPay").get("pricev0") == "7.50"
    assert ITEMS["DT3"].find("requiredExperiment").attrib == {"name": "empire_defense_tower_3_feature",
                                                              "variants": "2"}
    for name, experiment, level, reward in (("Q130D", "empire_defense_tower_feature", "10", "DT1"),
                                            ("Q130E", "empire_defense_tower_2_feature", "25", "DT2")):
        quest = QUEST[name]
        assert quest.get("activateExperimentNeeded") == experiment and quest.get("activateExperimentVariants") == "2"
        assert quest.find("requires").attrib == {"type": "level", "count": level}
        assert quest.find("reward").attrib == {"type": "item", "item": reward, "count": "1"}
        assert defense_tower.EXPERIMENTS[experiment] == 2
    assert set(defense_tower.EXPERIMENTS) == {"empire_defense_tower_feature", "empire_defense_tower_2_feature"}


def test_a_server_without_the_flag_changes_nothing_at_login(server):
    """The same save logs in twice, once with defense_tower doing its work and once with it taken out of the login:
    with the flag off the saves and the answers are equal, and no tower experiment or quest is in them."""
    runs = []
    for module_works in (True, False):
        with pytest.MonkeyPatch.context() as patch:
            if not module_works:
                patch.setattr(defense_tower, "update_defense_tower", lambda *args: None)
            client, sid = tower_save(server, level=40, objects=[tower_object("DT1", NOW + 100)],
                                     uid=895_100_000_001)
            runs.append((login(client), stored(server, sid)))
    (data, save), (without_data, without_save) = runs

    def stable(user):  # the id of the player and the neighbours differ from login to login
        user = copy.deepcopy(user)
        user["userInfo"]["player"].pop("uid"), user.pop("neighbors")
        return user

    assert stable(data) == stable(without_data)
    assert stable(save["user_object"]) == stable(without_save["user_object"])
    assert save["quests"] == without_save["quests"]
    assert not set(defense_tower.EXPERIMENTS) & set(data["experiments"])
    assert quest_of(save, "Q130D") is None and quest_of(save, "Q130E") is None


@pytest.mark.parametrize("level,quests", [(9, []), (10, ["Q130D"]), (25, ["Q130D", "Q130E"])])
def test_login_sets_the_experiments_and_the_tower_quests_follow_by_level(server, tower_on, level, quests):
    """Q130D needs level 10 and empire_defense_tower_feature == 2, Q130E level 25 and ..._2_feature == 2."""
    client, sid = tower_save(server, level=level)

    data = login(client)

    assert data["experiments"]["empire_defense_tower_feature"] == 2
    assert data["experiments"]["empire_defense_tower_2_feature"] == 2
    save = stored(server, sid)
    assert [n for n in ("Q130D", "Q130E") if quest_of(save, n)] == quests
    items = player_of(save)["inventory"]["items"]
    assert items.get("DT1", 0) == ("Q130D" in quests) and items.get("DT2", 0) == ("Q130E" in quests)
    assert bool(quest_of(save, "Q0770")) == ("Q130D" in quests)  # the sequel: place the tower
    assert bool(quest_of(save, "Q0229")) == ("Q130E" in quests)


def test_the_real_money_tower_is_not_offered(server, tower_on):
    """DT3 is requiredExperiment empire_defense_tower_3_feature == 2 and has only the USD button (openInAppPurchaseAPI
    is a stub in templates/js/empires.js): the experiment stays off so the store does not show a button that does
    nothing."""
    client, sid = tower_save(server, level=30)

    data = login(client)

    assert "empire_defense_tower_3_feature" not in data["experiments"]
    assert "openInAppPurchaseAPI" in open(os.path.join(HERE, "..", "templates", "js", "empires.js")).read()


def test_using_an_energy_drink_starts_the_tower_for_eight_hours(server):
    client, sid = tower_save(server, items={"B48": 2}, objects=[tower_object()])

    answers = batch(client, extend(0))

    assert answers[0]["errorType"] == 0 and answers[0]["data"]["id"] == TOWER_ID
    save = stored(server, sid)
    assert tower_of(save)["defenseTowerExpTS"] == NOW + EIGHT_HOURS
    assert player_of(save)["inventory"]["items"]["B48"] == 1
    assert player_of(save)["cash"] == 100


def test_a_second_drink_adds_eight_hours_to_the_running_time(server):
    client, sid = tower_save(server, items={"B48": 2}, objects=[tower_object(expires=NOW + 3600)])

    batch(client, extend(0))

    save = stored(server, sid)
    assert tower_of(save)["defenseTowerExpTS"] == NOW + 3600 + EIGHT_HOURS
    assert player_of(save)["inventory"]["items"]["B48"] == 1


def test_a_tower_that_has_run_out_starts_again_from_now(server):
    client, sid = tower_save(server, items={"B48": 1}, objects=[tower_object(expires=NOW - 5)])

    batch(client, extend(0))

    assert tower_of(stored(server, sid))["defenseTowerExpTS"] == NOW + EIGHT_HOURS


def test_buying_the_drink_takes_five_cash_and_leaves_the_inventory(server):
    """Player.buyItem(B48, true): cash -= the item's cash; DefenseTowerImmunityExtend.buyPart adds nothing."""
    client, sid = tower_save(server, cash=12, items={"B48": 1}, objects=[tower_object()])

    batch(client, extend(1))

    save = stored(server, sid)
    assert player_of(save)["cash"] == 12 - 5
    assert player_of(save)["inventory"]["items"] == {"B48": 1}
    assert tower_of(save)["defenseTowerExpTS"] == NOW + EIGHT_HOURS


@pytest.mark.parametrize("code", ["DT1", "DT2", "DT3"])
def test_the_towers_hold_as_many_drinks_as_their_slots(server, code):
    """createCards offers the buy/use button only while ceil(remaining / 8h) < maxSlots; a call past it changes
    nothing (no drink taken)."""
    client, sid = tower_save(server, items={"B48": 10}, objects=[tower_object(code)])

    batch(client, *[extend(0)] * (SLOTS[code] + 2))

    save = stored(server, sid)
    assert tower_of(save)["defenseTowerExpTS"] == NOW + SLOTS[code] * EIGHT_HOURS
    assert player_of(save)["inventory"]["items"]["B48"] == 10 - SLOTS[code]


def test_a_full_tower_does_not_take_cash(server):
    client, sid = tower_save(server, cash=50, objects=[tower_object("DT1", NOW + 3 * EIGHT_HOURS)])

    batch(client, extend(1))

    assert player_of(stored(server, sid))["cash"] == 50


def test_requests_the_client_cannot_make_change_nothing(server):
    """No drink to use, not enough cash to buy, a building that is not a tower, an object that is gone."""
    farm = {"id": 881002, "itemName": ITEMS["B48"].get("name"), "position": "40,40,0", "referenceItem": None,
            "state": "0"}
    client, sid = tower_save(server, cash=4, items={}, objects=[tower_object(), farm])

    answers = batch(client, extend(0), extend(1), extend(0, 881002), extend(0, 881999))

    assert [a["errorType"] for a in answers] == [0, 0, 0, 0]
    save = stored(server, sid)
    assert "defenseTowerExpTS" not in tower_of(save) and "defenseTowerExpTS" not in tower_of(save, 881002)
    assert player_of(save)["cash"] == 4 and player_of(save)["inventory"]["items"] == {}


def test_the_stored_time_comes_back_with_the_island_at_the_next_login(server, tower_on):
    """DefenseTowerDialogState.<init> reads defenseTowerExpTS from the world object: it has to survive F5."""
    client, sid = tower_save(server, items={"B48": 1}, objects=[tower_object()])
    batch(client, extend(0))

    data = login(client)

    (tower,) = [o for o in data["userInfo"]["world"]["objects"] if o["id"] == TOWER_ID]
    assert tower["defenseTowerExpTS"] == NOW + EIGHT_HOURS


def quest_state(name):
    return quest_engine.new_quest(quest_engine.lookup_quest(name))


def test_a_started_tower_finishes_the_activate_quest_and_starts_the_next_one(server, tower_on):
    """Q0771: task countDefenseTowerActive (DT1, total 1), reward coins 100, sequel Q0227."""
    quest = QUEST["Q0771"]
    assert quest.find("tasks/task").attrib["action"] == "countDefenseTowerActive"
    assert quest.find("reward").attrib == {"type": "coins", "count": "100"}
    assert [s.get("name") for s in quest.find("sequels")] == ["Q0227"]
    client, sid = tower_save(server, items={"B48": 1}, objects=[tower_object()], quests=[quest_state("Q0771")])
    coins = copy.deepcopy(stored(server, sid)["user_object"]["userInfo"]["world"]["resources"]["coins"])

    answers = batch(client, extend(0))

    save = stored(server, sid)
    assert quest_of(save, "Q0771")["complete"] is True
    assert quest_of(save, "Q0227") is not None
    assert save["user_object"]["userInfo"]["world"]["resources"]["coins"] == coins + 100
    assert any(q["name"] == "Q0771" for q in answers[0]["metadata"]["QuestComponent"])


def test_a_tower_that_is_already_running_counts_at_login(server, tower_on):
    client, sid = tower_save(server, objects=[tower_object("DT1", NOW + 600)], quests=[quest_state("Q0771")])

    login(client)

    assert quest_of(stored(server, sid), "Q0771")["complete"] is True


def test_an_idle_tower_does_not_finish_the_activate_quest(server, tower_on):
    client, sid = tower_save(server, objects=[tower_object("DT1", NOW - 600)], quests=[quest_state("Q0771")])

    login(client)

    assert quest_of(stored(server, sid), "Q0771")["complete"] is False


def occupy(client, bot):
    return batch(client, ("PVPService.occupationPlace", [str(bot["uid"]), 60, 60]))


def test_an_attack_with_the_tower_running_counts_for_the_attack_quest(server, tower_on):
    bot = bot_empires.bots()[0]
    client, sid = tower_save(server, objects=[tower_object("DT1", NOW + 600)], quests=[quest_state("Q0227")])

    answers = occupy(client, bot)

    assert answers[0]["errorType"] == 0
    assert quest_of(stored(server, sid), "Q0227")["progress"][0] == 1


def test_an_attack_with_the_tower_idle_does_not_count(server, tower_on):
    bot = bot_empires.bots()[0]
    client, sid = tower_save(server, objects=[tower_object("DT1", NOW - 1)], quests=[quest_state("Q0227")])

    occupy(client, bot)

    assert quest_of(stored(server, sid), "Q0227")["progress"][0] == 0


def test_an_attack_without_the_flag_does_not_count(server):
    bot = bot_empires.bots()[0]
    client, sid = tower_save(server, objects=[tower_object("DT1", NOW + 600)], quests=[quest_state("Q0227")])

    occupy(client, bot)

    assert quest_of(stored(server, sid), "Q0227")["progress"][0] == 0
