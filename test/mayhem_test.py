"""Raven Mayhem (mayhem.py), end to end through the AMF gateway where the client sends calls.

Expected values come from the client (assets/ZGame.109338.swf) and from the XML read here with ElementTree:
- MayhemManager.init reads player.mayhemEvents and runs at empire_buildable_mayhem_master == 3;
- the Parliament (CA2, ParliamentStateMachine builtState 9) goes to its state's glancingBlow / directHit state;
- TStartMayhemEvent(eventKey, endTime), TStopMayhemEvent(eventKey, averted), TResetParliament's third parameter
  is an object {parliamentDestroyed}, TResetParliamentDestroyed and TExpireAQuest(questName)."""
import copy
import itertools
import os
import xml.etree.ElementTree as ET

import pytest

import logger
import mayhem
import quest_engine
from session_layer_test import INIT_USER, batch, new_save, stored

empires_server = __import__('empires-server')

HERE = os.path.dirname(__file__)
XML = ET.parse(os.path.join(HERE, "..", "assets", "29oct2012", "gameSettings_with_fixes.xml")).getroot()
QUESTS = ET.parse(os.path.join(HERE, "..", "assets", "29oct2012", "questSettings_with_fixes.xml")).getroot()
PARLIAMENT = next(i for i in XML.find("items").findall("item") if i.get("code") == "CA2")
MACHINE = next(m for m in XML.iter("stateMachine") if m.get("name") == "ParliamentStateMachine")
BUILT = int(MACHINE.get("builtState"))
STATE_9 = next(s for s in MACHINE.iter("state") if s.get("stateName") == str(BUILT))
OBJECT_ID = 770001
UIDS = itertools.count(780_000_000_001)


@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    monkeypatch.setattr(logger.socketio, "emit", lambda *args, **kwargs: None)
    monkeypatch.setattr(empires_server.settings, "crash_log", False)


def mayhem_save(server, quests=(), events=None, state=BUILT, objects=()):
    """A level 30 player with a Parliament, in its built state unless told otherwise, and the given objects."""
    user_object = copy.deepcopy(INIT_USER)
    player = user_object["userInfo"]["player"]
    player["uid"], player["level"] = next(UIDS), 30
    if events is not None:
        player["mayhemEvents"] = events
    user_object["userInfo"]["world"]["objects"].append(
        {"id": OBJECT_ID, "itemName": PARLIAMENT.get("name"), "position": "30,30,0", "referenceItem": None,
         "state": state})
    user_object["userInfo"]["world"]["objects"].extend(copy.deepcopy(list(objects)))
    client, sid = new_save(server, user_object=user_object, quests=list(quests), fleets={}, battle=None,
                           population=None)
    return client, sid


def action(step, params):
    """TWorldState.signedWorldAction / TResetParliament.signedWorldAction: [step, the save object, m_params]."""
    return ("WorldService.performAction",
            [step, {"id": OBJECT_ID, "position": "30,30,0", "itemName": PARLIAMENT.get("name")}, [params]])


def parliament(save):
    return next(o for o in save["user_object"]["userInfo"]["world"]["objects"] if o["id"] == OBJECT_ID)


def events(save):
    return save["user_object"]["userInfo"]["player"]["mayhemEvents"]


def test_the_states_come_from_the_parliaments_state_machine():
    assert (BUILT, STATE_9.get("glancingBlow"), STATE_9.get("directHit")) == (9, "42", "57")


def test_login_gives_the_client_the_field_it_reads(monkeypatch):
    """Saves of earlier versions carry "m_mayhemEvents": null; MayhemManager.init reads player.mayhemEvents."""
    user = copy.deepcopy(INIT_USER)
    user["userInfo"]["player"].pop("mayhemEvents", None)
    user["userInfo"]["player"]["m_mayhemEvents"] = None
    user["experiments"] = {}
    monkeypatch.setattr(mayhem.settings, "mayhem", False)
    mayhem.update_mayhem(user)
    assert user["userInfo"]["player"]["mayhemEvents"] == {}
    assert "m_mayhemEvents" not in user["userInfo"]["player"]
    assert "empire_buildable_mayhem_master" not in user["experiments"]  # off unless --mayhem


def test_with_mayhem_on_login_sets_the_experiment_and_the_seen_motd(monkeypatch):
    """MayhemManager.init: getExperimentVariant('empire_buildable_mayhem_master') == 3 and
    player.getSeenFlag('motd_RavenMayhem') > 0 (its MOTD image is missing, so it is not shown)."""
    user = copy.deepcopy(INIT_USER)
    user["experiments"] = {}
    monkeypatch.setattr(mayhem.settings, "mayhem", True)
    mayhem.update_mayhem(user)
    assert user["experiments"]["empire_buildable_mayhem_master"] == 3
    assert user["userInfo"]["player"]["seenFlags"]["motd_RavenMayhem"] >= 1


def test_the_first_attack_damages_the_parliament_and_starts_the_clock(server):
    """MayhemManager.initiateMayhemEvents: setBuildingStateGlancingBlow, then TStartMayhemEvent with the end of
    the 4 days in seconds as a string (Number(endTime).toString())."""
    client, sid = mayhem_save(server)
    end = 1_800_000_000 + 4 * 24 * 60 * 60

    answers = batch(client, action("setBuildingStateGlancingBlow", {}),
                    ("WorldService.startMayhemEvent", ["IslandMayhemBuildAMS", str(end)]))

    assert [a["errorType"] for a in answers] == [0, 0]
    save = stored(server, sid)
    assert parliament(save)["state"] == int(STATE_9.get("glancingBlow"))
    assert events(save)["IslandMayhemBuildAMS"] == {"endTime": end}
    assert events(save)["DramaStarted"]  # the client never writes it; without it the attack would come again


def test_an_averted_attack_ends_the_clock_and_does_the_quest_task(server):
    """TStopMayhemEvent(key, true): QMLS1's task attackAverted (item CA2) is done; then resetParliament with
    {parliamentDestroyed: false} puts the Parliament back to builtState."""
    qmls1 = quest_engine.new_quest(quest_engine.lookup_quest("QMLS1"))
    xml_tasks = [t.get("action") for t in next(q for q in QUESTS.iter("quest") if q.get("name") == "QMLS1").iter("task")]
    assert xml_tasks == ["countState", "finishBuilding", "attackAverted"]
    client, sid = mayhem_save(server, quests=[qmls1], events={"IslandMayhemBuildAMS": {"endTime": 1}, "DramaStarted": True},
                              state=56)  # repaired up to one of QMLS1's states 53-56

    answers = batch(client, ("WorldService.stopMayhemEvent", ["IslandMayhemBuildAMS", True]),
                    action("resetParliament", {"parliamentDestroyed": False}))

    assert [a["errorType"] for a in answers] == [0, 0]
    save = stored(server, sid)
    assert events(save) == {"DramaStarted": True}
    quest = next(q for q in save["quests"] if q["name"] == "QMLS1")
    assert quest["completedTasks"] & (1 << 2)  # task i is bit i (quest_engine.new_quest); attackAverted is task 2
    assert parliament(save)["state"] == BUILT


def test_a_direct_hit_destroys_the_parliament_and_the_rebuild_resets_it(server):
    """doDirectHit: isParliamentDestroyed = true and the directHit state; TStopMayhemEvent(key, false) does no
    quest task; after the rebuild resetParliament {parliamentDestroyed: true}, resetParliamentDestroyed, and the
    client expires QMLS2."""
    qmls1 = quest_engine.new_quest(quest_engine.lookup_quest("QMLS1"))
    client, sid = mayhem_save(server, quests=[qmls1], events={"IslandMayhemBuildAMS": {"endTime": 1}})

    batch(client, action("setBuildingStateDirectHit", {}),
          ("WorldService.stopMayhemEvent", ["IslandMayhemBuildAMS", False]),
          ("WorldService.expireAQuest", ["QMLS1"]))
    save = stored(server, sid)
    assert parliament(save)["state"] == int(STATE_9.get("directHit"))
    assert events(save) == {"PARLIAMENT_DESTROYED": True}
    quest = next(q for q in save["quests"] if q["name"] == "QMLS1")
    assert not quest["completedTasks"] & (1 << 2) and quest["expired"]

    batch(client, action("resetParliament", {"parliamentDestroyed": True}))
    save = stored(server, sid)
    assert parliament(save)["state"] == BUILT
    assert events(save) == {"PARLIAMENT_DESTROYED": True}  # TResetParliament only sets the state

    answers = batch(client, ("WorldService.resetParliamentDestroyed", [{}]))

    assert answers[0]["errorType"] == 0
    assert events(stored(server, sid)) == {"PARLIAMENT_DESTROYED": False}


def test_the_glancing_blow_starts_the_quest_that_gives_the_ams(server):
    """QAMS1 (questSettings): task countState CA2 in states 42..56, reward the AMS; the glancing blow puts the
    Parliament into 42, so the quest is done right away, as when the client changes the state."""
    qams1 = next(q for q in QUESTS.iter("quest") if q.get("name") == "QAMS1")
    task = qams1.find("tasks").find("task")
    assert (task.get("action"), task.get("item"), STATE_9.get("glancingBlow") in task.get("state").split(",")) == \
        ("countState", "CA2", True)
    assert qams1.find("reward").get("item") == "AMS"
    client, sid = mayhem_save(server, quests=[quest_engine.new_quest(quest_engine.lookup_quest("QAMS1"))])

    batch(client, action("setBuildingStateGlancingBlow", {}))

    save = stored(server, sid)
    assert next(q for q in save["quests"] if q["name"] == "QAMS1")["complete"]
    assert save["user_object"]["userInfo"]["player"]["inventory"]["items"].get("AMS") == 1


def test_an_expired_quest_makes_no_more_progress(server):
    """After TStopMayhemEvent(key, false) the client expires QMLS1: the attack can no longer be averted, so a
    later attackAverted must not finish it (and pay its 2000 coins)."""
    client, sid = mayhem_save(server, quests=[quest_engine.new_quest(quest_engine.lookup_quest("QMLS1"))])

    batch(client, ("WorldService.expireAQuest", ["QMLS1"]),
          ("WorldService.stopMayhemEvent", ["IslandMayhemBuildAMS", True]))

    quest = next(q for q in stored(server, sid)["quests"] if q["name"] == "QMLS1")
    assert quest["expired"] and quest["completedTasks"] == 0


AMS = next(i for i in XML.find("items").findall("item") if i.get("code") == "AMS")


def test_finishing_a_parts_building_for_cash_builds_it(server):
    """Store.finishForCashConfirmed: the parts are bought first (TBuyItems), then TFinishBuildable (no third
    parameter) and BuildingFSMComponent.setCurrentState(builtState). For the AMS (AntiMissileStateMachine builtState
    from the XML) that also does QMLS1's task finishBuilding AMS (task 1)."""
    machine = next(m for m in XML.iter("stateMachine")
                   if m.get("name") == AMS.find("stateMachineValues").get("stateMachineName"))
    built = int(machine.get("builtState"))
    ams = {"id": OBJECT_ID + 1, "itemName": AMS.get("name"), "position": "40,30,0", "referenceItem": None, "state": 0}
    client, sid = mayhem_save(server, quests=[quest_engine.new_quest(quest_engine.lookup_quest("QMLS1"))],
                              objects=[ams])

    answers = batch(client, ("WorldService.performAction",
                             ["finishBuildable", {"id": OBJECT_ID + 1, "position": "40,30,0", "itemName": AMS.get("name")},
                              None]))

    assert answers[0]["errorType"] == 0
    save = stored(server, sid)
    ams = next(o for o in save["user_object"]["userInfo"]["world"]["objects"] if o["id"] == OBJECT_ID + 1)
    assert ams["state"] == built
    assert next(q for q in save["quests"] if q["name"] == "QMLS1")["completedTasks"] & (1 << 1)
