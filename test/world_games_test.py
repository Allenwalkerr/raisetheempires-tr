"""World Games (world_games.py), end to end through the AMF gateway where the client sends calls.

Expected values come from the client (assets/ZGame.109338.swf) and from the XML read here with ElementTree:
- WorldGamesPopUp.initState: the day's quest from int(timeRemaining / 86400) days left (18 -> QWG001 ... 2 -> QWG017);
- ZRTManager.init: the login answer's DATE_RANGE_OVERRIDES is a JSON string {key: {start, end}} (MM/DD/YYYY);
- WorldGamesPopUp.ongbtClicked / ongvsClicked / onghbClicked: 5 gold medals (WGM) for a unit, the unit codes are
  WorldGamesDialogState's UB90, UN13, UT94; TExchangeWorldGamesRewards sends performAction ExchangeWorldGamesRewards
  with {code} and onComplete adds answer.item;
- TGiftBuilding: GiftBuilding with {code: WGS2}, answer.item {WGS2: n}, and onComplete's own 5-medal exchanges
  (Gold Bull Tank, Golden Varun Submarine, Golden Horten Bomber, in that order)."""
import copy
import datetime
import itertools
import json
import os
import sys
import xml.etree.ElementTree as ET

import pytest
from flask import session

import bot_empires
import event_buildings
import init_settings
import logger
import quest_engine
import quest_trees
import world_games
from session_layer_test import INIT_USER, batch, new_save, stored

empires_server = __import__('empires-server')

HERE = os.path.dirname(__file__)
XML = ET.parse(os.path.join(HERE, "..", "assets", "29oct2012", "gameSettings_with_fixes.xml")).getroot()
QUESTS = ET.parse(os.path.join(HERE, "..", "assets", "29oct2012", "questSettings_with_fixes.xml")).getroot()
ITEMS = {i.get("code"): i for i in XML.find("items").findall("item")}
STADIUM = ITEMS["WGS1"]
START = datetime.date(2026, 11, 2)
# WorldGamesPopUp.initState: days left 18..2 are QWG001..QWG017, then the last 2 days: 19 days from the start
RUN_DAYS = 17 + 2
OBJECT_ID = 880001
UIDS = itertools.count(890_000_000_001)
SHIP = next(name for name, item in quest_trees.ITEMS_BY_NAME.items()
            if "W" in str(item.get("canBuildOn", "")) and int(item.get("sizeX", 1)) == 1)  # a ship: water near it
WATER_ITEM = {"id": 880100, "itemName": SHIP, "position": "20,30,0", "referenceItem": None, "state": "0"}
UNITS = {"UB90": "Golden_Horten_Bomber", "UN13": "Gold_Bull_Tank", "UT94": "Golden_Varun_Submarine"}
DIALOGS = os.path.join(HERE, "..", "assets", "sol_assets_octdict", "assets", "displays", "dialogs")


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
def games_on(monkeypatch):
    monkeypatch.setattr(init_settings, "worldgames", True)


def today(monkeypatch, day):
    monkeypatch.setattr(world_games, "_today", lambda: day)


def games_save(server, level=30, items=None, state=None, objects=(), quests=(), over=0, uid=None):
    """A save of a player who logged in before: the given inventory, games state and objects."""
    user_object = copy.deepcopy(INIT_USER)
    player = user_object["userInfo"]["player"]
    player["uid"], player["level"], player["worldGamesOver"] = uid or next(UIDS), level, over
    player["inventory"] = {"items": dict(items or {})}
    if state is not None:
        player["worldGames"] = state
    user_object["userInfo"]["world"]["objects"].extend(copy.deepcopy(list(objects)))
    return new_save(server, user_object=user_object, quests=list(quests), fleets={}, battle=None, population=None)


def stadium_object(state="1"):
    return {"id": OBJECT_ID, "itemName": STADIUM.get("name"), "position": "30,30,0", "referenceItem": None,
            "state": state}


def games_state(start=START, **extra):
    return dict({"start": start.isoformat(), "done": False, "speech": False}, **extra)


def over_state(**extra):
    """The 19 days of the games ran from 30 days before START."""
    return games_state(START - datetime.timedelta(days=30), **extra)


def login(client):
    """UserService.initUser: the answer's data is the user object the client reads."""
    answers = batch(client, ("UserService.initUser", [{}]))
    assert answers[0]["errorType"] == 0
    return answers[0]["data"]


def action(step, params):
    """TExchangeWorldGamesRewards / TGiftBuilding: [step, the stadium's save object, [m_item]] (signedWorldAction takes
    its parameters as ...rest: TWorldState.addChecksumToParams walks them by .length, so m_item arrives in a list)."""
    return ("WorldService.performAction",
            [step, {"id": OBJECT_ID, "position": "30,30,0", "itemName": STADIUM.get("name")}, [params]])


def inventory(server, sid):
    return stored(server, sid)["user_object"]["userInfo"]["player"]["inventory"]["items"]


def games_inventory(server, sid):
    """What the games touch: medals, reward units and the bowl (a login also refills other items)."""
    return {k: v for k, v in inventory(server, sid).items() if k in ("WGM", "WGS2") or k in UNITS}


def stadiums(save):
    return [o for o in save["user_object"]["userInfo"]["world"]["objects"] if o["itemName"] == STADIUM.get("name")]


def games_quests(save):
    return [q["name"] for q in save["quests"] if q["name"].startswith("QWG")]


def client_quest_of_the_day(overrides, now):
    """WorldGamesPopUp.initState: daysLeft = int(timeRemaining / 86400), timeRemaining = the end of the range (the
    date at 00:00 UTC, TimeUtil.dateToNumber) - now; days left 2..18 are QWG017..QWG001, otherwise no quest."""
    end = datetime.datetime.strptime(json.loads(overrides)["WORLD_GAMES_DATE_RANGE"]["end"], "%m/%d/%Y")
    days_left = int((end.replace(tzinfo=datetime.timezone.utc) - now).total_seconds() // 86400)
    return "QWG%03d" % (19 - days_left) if 2 <= days_left <= 18 else None


def test_the_flag_is_off_by_default_and_turned_on_by_its_option(monkeypatch):
    assert init_settings.worldgames is False
    monkeypatch.setattr(init_settings, "worldgames", False)  # restored after the test
    monkeypatch.setattr(sys, "argv", ["empires-server.py", "--worldgames"])
    init_settings.read_ops()
    assert init_settings.worldgames is True


def test_the_facts_the_module_relies_on_are_in_the_game_data():
    """The 17 quests, their experiment and level, the stadium and the units, from the XML."""
    quests = [q for q in QUESTS.iter("quest") if q.get("name", "").startswith("QWG")]
    assert [q.get("name") for q in quests] == world_games.QUESTS == ["QWG%03d" % i for i in range(1, 18)]
    for quest in quests:
        assert quest.get("activateExperimentNeeded") == "empire_battlegames_master"
        assert quest.get("activateExperimentVariants") == "3"
        assert quest.find("requires").attrib == {"type": "level", "count": "15"}
        assert quest.find("reward").attrib == {"type": "item", "item": "WGM", "count": "1"}
    assert world_games.EXPERIMENTS == {"empire_battlegames_master": 3}
    assert (STADIUM.get("buyable"), STADIUM.get("placeable"), STADIUM.get("storable"), STADIUM.findtext("canBuildOn")) \
        == ("false", "false", "true", "W")
    assert ITEMS["WGS2"].get("placeable") == "true"  # the bowl is placed from the inventory
    assert {code: ITEMS[code].get("name") for code in UNITS} == UNITS
    assert XML.find("worldGames").find("requiredDate").get("overrideKey") == world_games.DATE_KEY


def test_a_server_without_the_flag_changes_nothing_at_login(server, monkeypatch, login_clock):
    """The same save logs in twice, once with world_games doing its work and once with it taken out of the login: with
    the flag off the two saves and the two answers are equal; and nothing of the games is in them."""
    today(monkeypatch, START)
    runs = []
    for module_works in (True, False):
        if not module_works:
            monkeypatch.setattr(world_games, "update_world_games", lambda *args: None)
        client, sid = games_save(server, level=40, objects=[WATER_ITEM], uid=895_000_000_001)
        data = login(client)
        runs.append((data, stored(server, sid)))
    (data, save), (without_data, without_save) = runs

    def stable(user):  # the id of the player and the neighbours differ from login to login
        user = copy.deepcopy(user)
        user["userInfo"]["player"].pop("uid"), user.pop("neighbors")
        user.pop("leaderboards", None)  # in the answer only: scores by the ids of the player and the neighbours
        return user

    assert stable(data) == stable(without_data)
    assert stable(save["user_object"]) == stable(without_save["user_object"])
    assert save["quests"] == without_save["quests"]
    assert "empire_battlegames_master" not in data["experiments"] and "DATE_RANGE_OVERRIDES" not in data
    assert not games_quests(save) and not stadiums(save)
    assert "worldGames" not in save["user_object"]["userInfo"]["player"]
    assert save["user_object"]["userInfo"]["player"]["worldGamesOver"] == 0


@pytest.mark.parametrize("day", [0, 1, 7, 16])
def test_login_puts_the_stadium_the_date_range_and_the_quest_of_the_day_into_the_save(server, games_on, monkeypatch,
                                                                                    day):
    """The quest started is the one the client's window shows for the served range (days left 18 -> QWG001 ...)."""
    today(monkeypatch, START + datetime.timedelta(days=day))
    client, sid = games_save(server, objects=[WATER_ITEM], state=games_state())

    data = login(client)

    noon = datetime.datetime.combine(START + datetime.timedelta(days=day), datetime.time(12), datetime.timezone.utc)
    expected = client_quest_of_the_day(data["DATE_RANGE_OVERRIDES"], noon)
    assert expected == "QWG%03d" % (day + 1)
    save = stored(server, sid)
    assert games_quests(save) == [expected]
    assert data["experiments"]["empire_battlegames_master"] == 3
    (stadium,) = stadiums(save)
    assert stadium["state"] == "1" and stadium["itemName"] == STADIUM.get("name")


def test_the_range_is_valid_for_the_client(server, games_on, monkeypatch):
    """ZRTManager.addDateRange keeps a range whose both dates pass isValidDateFormat (zero padded MM/DD/YYYY) and
    start < end; the answer's DATE_RANGE_OVERRIDES is a JSON string (JSON.decode)."""
    today(monkeypatch, START)
    client, sid = games_save(server, objects=[WATER_ITEM], state=games_state())

    data = login(client)

    assert isinstance(data["DATE_RANGE_OVERRIDES"], str)
    games_range = json.loads(data["DATE_RANGE_OVERRIDES"])["WORLD_GAMES_DATE_RANGE"]
    assert games_range == {"start": "11/02/2026", "end": "11/21/2026"}


def test_the_first_login_starts_the_games_today_for_a_player_of_level_15(server, games_on, monkeypatch):
    today(monkeypatch, START)
    client, sid = games_save(server, level=15, objects=[WATER_ITEM])

    login(client)

    save = stored(server, sid)
    assert save["user_object"]["userInfo"]["player"]["worldGames"]["start"] == START.isoformat()
    assert games_quests(save) == ["QWG001"]
    assert len(stadiums(save)) == 1


def test_below_level_15_nothing_starts(server, games_on, monkeypatch):
    today(monkeypatch, START)
    client, sid = games_save(server, level=14, objects=[WATER_ITEM])

    data = login(client)

    save = stored(server, sid)
    assert "DATE_RANGE_OVERRIDES" not in data
    assert not games_quests(save) and not stadiums(save)


def test_a_new_day_ends_the_quests_of_the_days_before_and_keeps_the_finished_ones(server, games_on, monkeypatch):
    today(monkeypatch, START + datetime.timedelta(days=2))
    done = quest_engine.new_quest(quest_engine.lookup_quest("QWG001"))
    done.update({"complete": True, "completedTasks": 7})
    open_quest = quest_engine.new_quest(quest_engine.lookup_quest("QWG002"))
    client, sid = games_save(server, objects=[WATER_ITEM, stadium_object()], quests=[done, open_quest],
                             state=games_state())

    login(client)

    quests = {q["name"]: q for q in stored(server, sid)["quests"] if q["name"].startswith("QWG")}
    assert sorted(quests) == ["QWG001", "QWG002", "QWG003"]
    assert (quests["QWG001"]["complete"], quests["QWG001"]["expired"]) == (True, False)
    assert (quests["QWG002"]["complete"], quests["QWG002"]["expired"]) == (False, True)
    assert (quests["QWG003"]["complete"], quests["QWG003"]["expired"]) == (False, False)
    assert len(stadiums(stored(server, sid))) == 1  # the one that was there, no second stadium


def test_finishing_a_quest_gives_the_gold_medal(server):
    """The reward of QWG001 is 1 WGM (questSettings): the quest engine puts it into the inventory."""
    client, sid = games_save(server)
    with server.test_request_context():
        session["user_object"], session["quests"] = stored(server, sid)["user_object"], []
        quest_engine.do_quest_rewards(quest_engine.lookup_quest("QWG001"), {"newPVE": 0})
        assert session["user_object"]["userInfo"]["player"]["inventory"]["items"]["WGM"] == 1


@pytest.mark.parametrize("code", sorted(UNITS))
def test_exchanging_5_medals_gives_the_unit(server, code):
    client, sid = games_save(server, items={"WGM": 12, "UB90": 1})

    answers = batch(client, action("ExchangeWorldGamesRewards", {"code": code}))

    assert answers[0]["errorType"] == 0 and answers[0]["data"]["id"] == OBJECT_ID
    items = inventory(server, sid)
    assert items["WGM"] == 12 - 5
    assert items[code] == (2 if code == "UB90" else 1)
    assert {k for k in items if k.startswith("U")} == {"UB90", code}


def test_the_last_5_medals_are_all_gone_and_fewer_than_5_buy_nothing(server):
    client, sid = games_save(server, items={"WGM": 5})
    batch(client, action("ExchangeWorldGamesRewards", {"code": "UN13"}))
    assert inventory(server, sid) == {"UN13": 1}

    client, sid = games_save(server, items={"WGM": 4})
    batch(client, action("ExchangeWorldGamesRewards", {"code": "UN13"}))
    assert inventory(server, sid) == {"WGM": 4}


def test_an_exchange_for_something_that_is_not_a_reward_unit_is_ignored(server):
    client, sid = games_save(server, items={"WGM": 20})
    answers = batch(client, action("ExchangeWorldGamesRewards", {"code": "UB01"}),
                    action("ExchangeWorldGamesRewards", {}))
    assert [a["errorType"] for a in answers] == [0, 0]
    assert inventory(server, sid) == {"WGM": 20}


def test_the_answer_carries_the_item_only_when_the_reward_popup_can_open(server, monkeypatch):
    """TExchangeWorldGamesRewards.onComplete opens WorldGamesRewardPopUp (PU_WorldGamesPopup.swf) for every key of
    answer.item; the swf is not in the assets, so without it there is no item and the client does not freeze."""
    client, sid = games_save(server, items={"WGM": 20})
    monkeypatch.setattr(world_games, "REWARD_POPUP", os.path.join("assets", "no-such-popup.swf"))
    answers = batch(client, action("ExchangeWorldGamesRewards", {"code": "UT94"}))
    assert "item" not in answers[0]["data"]

    monkeypatch.setattr(world_games, "REWARD_POPUP", os.path.join("assets", "sol_assets_octdict", "assets",
                                                                  "displays", "dialogs", "PU_WorldGamesMain.swf"))
    answers = batch(client, action("ExchangeWorldGamesRewards", {"code": "UT94"}))
    assert answers[0]["data"]["item"] == {"UT94": 1}
    assert inventory(server, sid) == {"WGM": 10, "UT94": 2}  # both exchanges are stored either way


def test_the_gift_after_the_end_gives_the_bowl_and_spends_leftover_medals_like_the_client(server, games_on,
                                                                                         monkeypatch):
    """TGiftBuilding.onComplete: 5 medals -> Gold Bull Tank, then 5 -> Golden Varun Submarine, then 5 -> Golden Horten
    Bomber, each if 5 are left; answer.item {WGS2: 1} puts the bowl into the inventory (Speech_WorldGames_03)."""
    today(monkeypatch, START)
    client, sid = games_save(server, items={"WGM": 12}, state=over_state(), objects=[stadium_object()])

    answers = batch(client, action("GiftBuilding", {"code": "WGS2"}))

    assert answers[0]["data"]["item"] == {"WGS2": 1}
    assert inventory(server, sid) == {"WGM": 2, "UN13": 1, "UT94": 1, "WGS2": 1}
    save = stored(server, sid)
    assert not stadiums(save)  # the client clears it (clickNextStateClientUpdateOnly), the save must agree
    assert save["user_object"]["userInfo"]["player"]["worldGames"]["done"]
    assert save["user_object"]["userInfo"]["player"]["worldGamesOver"] == 0  # the client shows the speech itself


def test_the_third_exchange_of_the_gift_is_the_bomber(server, games_on, monkeypatch):
    today(monkeypatch, START)
    client, sid = games_save(server, items={"WGM": 17}, state=over_state(), objects=[stadium_object()])
    batch(client, action("GiftBuilding", {"code": "WGS2"}))
    assert inventory(server, sid) == {"WGM": 2, "UN13": 1, "UT94": 1, "UB90": 1, "WGS2": 1}


def test_without_a_medal_won_there_is_no_bowl(server, games_on, monkeypatch):
    """answer.item {WGS2: 0}: TGiftBuilding.onComplete shows Speech_WorldGames_04 and adds nothing."""
    today(monkeypatch, START)
    client, sid = games_save(server, items={}, state=over_state(), objects=[stadium_object()])

    answers = batch(client, action("GiftBuilding", {"code": "WGS2"}))

    assert answers[0]["data"]["item"] == {"WGS2": 0}
    assert inventory(server, sid) == {}
    assert not stadiums(stored(server, sid))


def test_a_player_who_spent_all_medals_in_the_window_still_gets_the_bowl(server, games_on, monkeypatch):
    won = quest_engine.new_quest(quest_engine.lookup_quest("QWG001"))
    won.update({"complete": True, "completedTasks": 7})
    client, sid = games_save(server, items={"UN13": 1}, state=over_state(), objects=[stadium_object()], quests=[won])
    today(monkeypatch, START)

    answers = batch(client, action("GiftBuilding", {"code": "WGS2"}))

    assert answers[0]["data"]["item"] == {"WGS2": 1}
    assert inventory(server, sid) == {"UN13": 1, "WGS2": 1}


def test_the_gift_comes_only_once_and_a_call_without_code_does_nothing(server, games_on, monkeypatch):
    """WorldGamesPopUp.onTimer sends GiftBuilding without a code once a day in the last 2 days (DUMMYTXN): the
    client does nothing with its answer."""
    today(monkeypatch, START)
    client, sid = games_save(server, items={"WGM": 1}, state=over_state(), objects=[stadium_object()])

    answers = batch(client, action("GiftBuilding", None))
    assert "item" not in answers[0]["data"] and inventory(server, sid) == {"WGM": 1}
    assert len(stadiums(stored(server, sid))) == 1

    batch(client, action("GiftBuilding", {"code": "WGS2"}))
    answers = batch(client, action("GiftBuilding", {"code": "WGS2"}))
    assert "item" not in answers[0]["data"]
    assert inventory(server, sid) == {"WGS2": 1, "WGM": 1}


def test_a_login_after_the_end_does_the_gift_and_shows_the_speech_once(server, games_on, monkeypatch):
    """Player.preLoadObject reads player.worldGamesOver, ZGame.showWorldGamesSpeech shows Speech_WorldGames_03 for 1
    and _04 for 2; nothing resets it on the client, so the next login's answer must carry 0."""
    today(monkeypatch, START)
    client, sid = games_save(server, items={"WGM": 6}, state=over_state(), objects=[WATER_ITEM, stadium_object()])

    data = login(client)

    assert data["userInfo"]["player"]["worldGamesOver"] == 1
    assert games_inventory(server, sid) == {"WGM": 1, "UN13": 1, "WGS2": 1}
    assert not stadiums(stored(server, sid))
    assert not games_quests(stored(server, sid))

    assert login(client)["userInfo"]["player"]["worldGamesOver"] == 0
    assert games_inventory(server, sid) == {"WGM": 1, "UN13": 1, "WGS2": 1}  # and no second gift, no new games
    assert not stadiums(stored(server, sid))


def test_a_login_after_the_end_without_a_medal_says_so(server, games_on, monkeypatch):
    today(monkeypatch, START)
    client, sid = games_save(server, items={}, state=over_state(), objects=[WATER_ITEM, stadium_object()])

    data = login(client)

    assert data["userInfo"]["player"]["worldGamesOver"] == 2
    assert games_inventory(server, sid) == {}


def test_the_last_two_days_use_the_main_window_as_the_missing_final_dialog(server):
    """WorldGamesPopUp.<init> loads PU_WorldGamesFinalDialog.swf in the last 2 days (and after QWG017); it is not in
    the assets, the main window's swf is sent for it."""
    assert not os.path.exists(os.path.join(DIALOGS, "PU_WorldGamesFinalDialog.swf"))
    with open(os.path.join(DIALOGS, "PU_WorldGamesMain.swf"), "rb") as f:
        main = f.read()

    response = server.test_client().get("/nullassets/displays/dialogs/PU_WorldGamesFinalDialog.swf")

    assert response.status_code == 200 and response.data == main


@pytest.mark.parametrize("days_in", [0, RUN_DAYS - 2])
def test_a_gift_before_the_end_does_not_end_the_games(server, games_on, monkeypatch, days_in):
    """A client whose clock is wrong (the Ruffle emulator) sent TGiftBuilding on the first day; the games must go on:
    no bowl, the medals and the stadium stay, not done. The end date is the start + RUN_DAYS (19, the XML range)."""
    today(monkeypatch, START + datetime.timedelta(days=days_in))
    client, sid = games_save(server, items={"WGM": 12}, state=games_state(), objects=[stadium_object()])

    answers = batch(client, action("GiftBuilding", {"code": "WGS2"}))

    assert "item" not in answers[0]["data"]
    assert inventory(server, sid) == {"WGM": 12}
    save = stored(server, sid)
    assert stadiums(save) and not save["user_object"]["userInfo"]["player"]["worldGames"]["done"]


def test_a_gift_on_the_last_day_by_the_clients_clock_ends_the_games(server, games_on, monkeypatch):
    """A day of clock difference is allowed: on the day before the server's end date the gift still ends the games."""
    today(monkeypatch, START + datetime.timedelta(days=RUN_DAYS - 1))
    client, sid = games_save(server, items={"WGM": 5}, state=games_state(), objects=[stadium_object()])

    answers = batch(client, action("GiftBuilding", {"code": "WGS2"}))

    assert answers[0]["data"]["item"] == {"WGS2": 1}
