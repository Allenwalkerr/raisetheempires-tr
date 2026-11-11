"""The parts of a building finished the normal way (parts_building.py), end to end through the AMF gateway.

Expected values come from the client (assets/ZGame.109338.swf, read with turkce/araclar/abc.py) and from the XML read
here with ElementTree:
- PartsGather.onFinishClick: when canFinish, for each slot Player.removeInventoryItem(partItem.code, requiredCount),
  then completePartsItem -> FINISHED -> BuildingPartsDialogState.onFinished -> clickNextState (a setState).
- PartsGather.updateSlots: requiredCount = PartsBuildingItem.getPartCountForIndex(i) for the first
  min(numParts, NUM_SLOTS = 4) parts.
- PartsBuildingItem.getPartCountForIndex: partsAsnCountModifier (experiment at its variant): clamp(asn * asnMultiplier,
  min, max); else no partsExperiment child: part count; else countv6..countv2 for ZGlobal.EXPERIMENT_BUILDING_BUILDABLE_
  PARTS_V6..V2 (6..2), anything else countv1.
- Player.removeInventoryItem: only with at least that many in the inventory.
- Store.finishForCashConfirmed: the client removes no parts, it buys the missing ones and sends finishBuildable."""
import copy
import itertools
import os
import xml.etree.ElementTree as ET

import pytest

import logger
import parts_building
from session_layer_test import INIT_USER, batch, new_save, stored

empires_server = __import__('empires-server')

HERE = os.path.dirname(__file__)
XML = ET.parse(os.path.join(HERE, "..", "assets", "29oct2012", "gameSettings_with_fixes.xml")).getroot()
ITEMS = {i.get("name"): i for i in XML.find("items").findall("item")}
MACHINES = {m.get("name"): m for m in XML.iter("stateMachine")}
OBJECT_ID = 880001
UIDS = itertools.count(880_000_000_001)

PARADE = ITEMS["Army Parade"]  # DB01: partsExperiment empire_buildable_army_parade_parts, 4 parts with countv1..v5
GENERATOR = ITEMS["ElementZGenerator"]  # DB15: partsAsnCountModifier, parts with only count="8"
PARTS_STATE = "19"  # BuildingPartsDialog in DefaultDecoBuildableStateMachine, clickNext 20


def states(item):
    return MACHINES[item.find("stateMachineValues").get("stateMachineName")].iter("state")


def state(item, name):
    return next(s for s in states(item) if s.get("stateName") == str(name))


def parts_state(item):
    """The state of the building where the parts dialog opens."""
    return next(s for s in states(item) if s.get("className") == "BuildingPartsDialog").get("stateName")


def parts(item):
    return item.findall("part")


@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    monkeypatch.setattr(logger.socketio, "emit", lambda *args, **kwargs: None)
    monkeypatch.setattr(empires_server.settings, "crash_log", False)


def save_with(server, item, object_state, inventory, **user_values):
    """A level 40 player with the building in the given state and the given inventory."""
    user_object = copy.deepcopy(INIT_USER)
    player = user_object["userInfo"]["player"]
    player["uid"], player["level"] = next(UIDS), 40
    player["inventory"] = {"items": dict(inventory)}
    user_object.update(user_values)
    user_object["userInfo"]["world"]["objects"].append(
        {"id": OBJECT_ID, "itemName": item.get("name"), "position": "30,30,0", "referenceItem": None,
         "state": object_state})
    return new_save(server, user_object=user_object, quests=[], fleets={}, battle=None, population=None)


def action(step, item, params):
    return ("WorldService.performAction",
            [step, {"id": OBJECT_ID, "position": "30,30,0", "itemName": item.get("name")}, params])


def set_state(item):
    """TWorldState: the click on the building; the third parameter is [{referenceItem, cancel...}]."""
    return action("setState", item, [{"referenceItem": None, "cancel": False}])


def result(server, sid):
    save = stored(server, sid)
    world = save["user_object"]["userInfo"]["world"]["objects"]
    return (save["user_object"]["userInfo"]["player"]["inventory"]["items"],
            next(o for o in world if o["id"] == OBJECT_ID))


def parade_count(part, variant):
    """The rule of getPartCountForIndex for the Army Parade (it has a partsExperiment): V2..V6 read countv2..countv6,
    everything else countv1. An attribute the XML does not have (the Parade has no countv6) is undefined in the
    client, which updateSlots converts with convert_i to 0."""
    return int(part.get("countv%d" % variant if 2 <= variant <= 6 else "countv1", 0))


def test_the_test_data_is_what_the_client_reads():
    assert [p.get("code") for p in parts(PARADE)] == ["B438", "B439", "B440", "B441"]
    assert PARADE.find("partsExperiment").text == "empire_buildable_army_parade_parts"
    assert state(PARADE, PARTS_STATE).get("className") == "BuildingPartsDialog"
    assert state(PARADE, PARTS_STATE).get("clickNext") == "20"
    assert [int(p.get("countv1")) for p in parts(PARADE)] == [8, 8, 8, 8]
    assert [int(p.get("countv3")) for p in parts(PARADE)] == [6, 6, 6, 6]


@pytest.mark.parametrize("variant", [0, 1, 2, 3, 5, 6, 7])
def test_finishing_the_parts_dialog_removes_the_parts_the_client_asked_for(server, variant):
    experiment = PARADE.find("partsExperiment").text
    have = {p.get("code"): parade_count(p, variant) + 3 for p in parts(PARADE)}
    client, sid = save_with(server, PARADE, PARTS_STATE, dict(have, B999=5), experiments={experiment: variant})

    answers = batch(client, set_state(PARADE))

    assert answers[0]["errorType"] == 0
    items, building = result(server, sid)
    # each part: what the player had, 3 more than asked, minus what the client asked for
    assert {code: items[code] for code in have} == {code: 3 for code in have}
    assert items["B999"] == 5  # not a part of this building
    assert building["state"] != int(PARTS_STATE)


def test_the_first_part_the_player_is_short_of_stays(server):
    """Player.removeInventoryItem does nothing when the inventory has fewer than asked (canFinish would not have
    let the client get there, but the server may have lost some)."""
    short, others = parts(PARADE)[0], parts(PARADE)[1:]
    inventory = {short.get("code"): parade_count(short, 0) - 1}
    inventory.update({p.get("code"): parade_count(p, 0) for p in others})
    client, sid = save_with(server, PARADE, PARTS_STATE, inventory)

    batch(client, set_state(PARADE))

    items, _ = result(server, sid)
    assert items[short.get("code")] == parade_count(short, 0) - 1
    assert [items[p.get("code")] for p in others] == [0, 0, 0]  # the 0 stays in the inventory


def test_a_click_on_a_state_that_is_not_a_parts_dialog_removes_nothing(server):
    """A state of the same building that is no parts dialog and can be clicked: the parts stay."""
    other = next(s for s in states(PARADE) if s.get("className") != "BuildingPartsDialog" and s.get("clickNext")
                 and not s.get("autoNext") and s.get("stateName") not in ("0",))
    inventory = {p.get("code"): 20 for p in parts(PARADE)}
    client, sid = save_with(server, PARADE, other.get("stateName"), inventory)

    answers = batch(client, set_state(PARADE))

    assert answers[0]["errorType"] == 0
    items, _ = result(server, sid)
    assert items == inventory


def test_finishing_for_cash_removes_no_parts(server):
    """Store.finishForCashConfirmed removes nothing from the inventory: TBuyItems pays for the missing parts and
    TFinishBuildable (no third parameter) builds the building."""
    inventory = {p.get("code"): 20 for p in parts(PARADE)}
    client, sid = save_with(server, PARADE, PARTS_STATE, inventory)

    batch(client, action("finishBuildable", PARADE, None))

    items, building = result(server, sid)
    assert items == inventory
    machine = MACHINES[PARADE.find("stateMachineValues").get("stateMachineName")]
    assert building["state"] == int(machine.get("builtState"))


@pytest.mark.parametrize("asn,expected", [(1, 4), (3, 6), (10, 14)])
def test_asn_modifier_counts(server, asn, expected):
    """ElementZGenerator: partsAsnCountModifier asnIdentifier=ElementZGenerator min=4 max=14 asnMultiplier=2
    experiment=empire_buildable_zgenerator_partsasn variant=2: at that variant clamp(playerAsn * 2, 4, 14) for every
    part, partsGatherInitAsn being a number (no entry for the identifier). asn 1 -> 2 -> min 4, 3 -> 6, 10 -> 20 -> max 14."""
    modifier = GENERATOR.find("partsAsnCountModifier")
    assert (modifier.get("min"), modifier.get("max"), modifier.get("asnMultiplier"), modifier.get("variant")) == \
           ("4", "14", "2", "2")
    inventory = {p.get("code"): 20 for p in parts(GENERATOR)}
    client, sid = save_with(server, GENERATOR, parts_state(GENERATOR), inventory,
                            experiments={modifier.get("experiment"): 2}, playerAsn=asn, partsGatherInitAsn=1)

    batch(client, set_state(GENERATOR))

    items, _ = result(server, sid)
    assert {code: 20 - items[code] for code in inventory} == {code: expected for code in inventory}


def test_without_the_asn_experiment_the_generator_asks_for_count(server):
    """The experiment is not at the modifier's variant and the item has no partsExperiment: the part's count (8)."""
    assert GENERATOR.find("partsExperiment") is None
    inventory = {p.get("code"): 20 for p in parts(GENERATOR)}
    client, sid = save_with(server, GENERATOR, parts_state(GENERATOR), inventory)

    batch(client, set_state(GENERATOR))

    items, _ = result(server, sid)
    assert {code: 20 - items[code] for code in inventory} == {p.get("code"): int(p.get("count")) for p in parts(GENERATOR)}


def test_every_state_class_is_decided_by_the_client_classes():
    """Classes of the XML states: the ones whose dialog extends BuildingPartsDialogState and whose PartsGather
    removes the parts are in DIALOG_CLASSES. The event buildings (their own handling in event_buildings.py) and the
    MechLab (titan_lab.py; MechLabPartsGather.onFinish removes nothing) are not."""
    in_xml = {s.get("className") for m in MACHINES.values() for s in m.iter("state")
              if "Parts" in s.get("className", "") or s.get("className", "") in
              ("VolcanoPowerDialog", "NuclearPowerDialog", "CyclonePowerDialog", "DeepSeaDrillDialog",
               "MeteoriteMiningDialog", "VolcanoReskin6Dialog")}
    assert in_xml - set(parts_building.DIALOG_CLASSES) == {
        "MechLabPartsDialog", "VolcanoPowerDialog", "NuclearPowerDialog", "CyclonePowerDialog",
        "DeepSeaDrillDialog", "MeteoriteMiningDialog", "VolcanoReskin6Dialog"}
    assert set(parts_building.DIALOG_CLASSES) <= in_xml
