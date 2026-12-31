"""Neighborhood (neighborhood.py), end to end through the AMF gateway where the client sends calls.

Expected values come from the client (assets/ZGame.109338.swf, read with turkce/araclar/abc.py) and from the XML read
here with ElementTree, never from the server's own output:
- TGetNeighborhoodInfo.perform / TNeighborhoodAdd.perform / TNeighborhoodRemove.perform / THarvestNeighborhood.perform:
  performAction steps NeighborhoodInfo [{id}], addItem [house, {block}], removeItem [house, {block}], harvest [[ids]];
  TWorldState.signedWorldAction takes ...rest, so the third parameter is a list (Transaction/TWorldState flags);
- NeighborhoodDialog.onHarvestFinal: a house is harvested when its harvest_info entry has duration == -1, it pays
  int(coins), int(xp), energy int(energy) and, for a block with NUM_SLOTS (5) houses, int(bonusInfo[block - 1] * the
  coins of that block / 100) with bonusInfo 5, 7, 10 (NeighborhoodDialog.<init>); the energy must be there first
  (PlayerResources.checkResourceAmount: energy + the negative sum >= 0);
- NeighborhoodDialog.setupUI: four cards per block and a fifth in blocks 2 and 3, in block 1 only with slot_unlocked;
  NUM_CREW = 3 and CREW_COST = 3 (NeighborhoodDialog constants), blocks of a stage = the state's blocks attribute;
- NeighborhoodDialogState.enter: the workers of the houses inside count for the population;
- GMNeighborhoodAdd.canBeSelected: a built (BehaviorState.isBuilt) house, type building subtype residential;
- the house's own cycle (DefaultHouseStateMachine in the XML): state 9 harvestable (multiharvestable), its clickNext
  state 10 pays $CollectingTaxesCoins, xp $WorkersSpawnedXP (default 1), energy -1 and goes on to state 8, maturing
  for $MaturingDuration;
- PartsGather.onFinishClick / NeighborhoodDialogState.showPartDialog: the parts of the state's partsFrom item are taken.
"""
import copy
import itertools
import os
import sys
import time
import types
import xml.etree.ElementTree as ET

import pyamf
import pytest

import bot_empires
import event_buildings
import init_settings
import logger
import neighborhood
import quest_engine
import quest_trees
from session_layer_test import INIT_USER, batch, new_save, stored

empires_server = __import__('empires-server')

HERE = os.path.dirname(__file__)
XML = ET.parse(os.path.join(HERE, "..", "assets", "29oct2012", "gameSettings_with_fixes.xml")).getroot()
QUESTS = ET.parse(os.path.join(HERE, "..", "assets", "29oct2012", "questSettings_with_fixes.xml")).getroot()
ITEMS = {i.get("code"): i for i in XML.find("items").findall("item")}
BY_NAME = {i.get("name"): i for i in XML.find("items").findall("item")}
MACHINES = {m.get("name"): m for m in XML.iter("stateMachine")}
QUEST = {q.get("name"): q for q in QUESTS.iter("quest")}
NOW = 1_800_000_000  # seconds
NB_ID = 770001
UIDS = itertools.count(897_000_000_001)
SECONDS = {"s": 1, "m": 60, "h": 3600, "d": 86400}
NUM_SLOTS, NUM_CREW, CREW_COST = 5, 3, 3  # NeighborhoodDialog.<cinit> / constants
BONUS = {1: 5, 2: 7, 3: 10}  # NeighborhoodDialog.<init>: bonusInfo.push(5), push(7), push(10)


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


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    monkeypatch.setattr(neighborhood, "time", types.SimpleNamespace(time=lambda: NOW))


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setattr(init_settings, "neighborhood", True)


# ---- the game data the tests rely on -----------------------------------------------------------------------------

def seconds(duration):
    return int(duration[:-1]) * SECONDS[duration[-1]]


def define(item, name):
    return next(d.get("value") for d in item.find("stateMachineValues").findall("define") if d.get("name") == name)


def machine_state(machine, number):
    return next(s for s in MACHINES[machine].iter("state") if s.get("stateName") == str(number))


def cycle(code):
    """What a house of this item pays per harvest and how long it matures, from the XML (DefaultHouseStateMachine
    states 8 maturing, 9 harvesting, 10 spawning)."""
    item = ITEMS[code]
    assert item.find("stateMachineValues").get("stateMachineName") == "DefaultHouseStateMachine"
    paying = machine_state("DefaultHouseStateMachine", 10)
    assert paying.get("coins") == "$CollectingTaxesCoins:25" and paying.get("xp") == "$WorkersSpawnedXP:1"
    return {"coins": int(define(item, "$CollectingTaxesCoins")), "maturing": define(item, "$MaturingDuration"),
            "xp": 1, "energy": int(paying.get("energy")), "workers": int(item.find("yield").get("workers")),
            "name": item.get("name")}


H01, H03 = cycle("H01"), cycle("H03")  # Small Bungalow: 80 coins, 1h; Large Bungalow: 540 coins, 36h


def required_xp(level):
    return int(next(l for l in XML.find("levels").findall("level") if l.get("num") == str(level)).get("requiredXP"))


# ---- saves and calls ---------------------------------------------------------------------------------------------

def house(house_id, cycle_=H01, state="9", last=None, position="40,40,0", **extra):
    """A finished house; state 9 is harvestable, state 8 waits (lastUpdated in ms, the server's own unit)."""
    return {"id": house_id, "itemName": cycle_["name"], "position": position, "referenceItem": None, "state": state,
            "lastUpdated": (NOW - 600) * 1000 if last is None else last, **extra}


def neighborhood_object(state="20", blocks=None, crew=None, object_id=NB_ID):
    obj = {"id": object_id, "itemName": "Neighborhood", "position": "30,30,0", "referenceItem": None, "state": state}
    if blocks is not None:
        obj["blocks"] = {"block%d" % number: list(houses) for number, houses in blocks.items()}
    if crew is not None:
        obj["crewInfo"] = list(crew)
    return obj


def make_save(server, objects=(), level=5, cash=100, energy=40, items=None, quests=(), experiments=None, uid=None):
    user_object = copy.deepcopy(INIT_USER)
    player = user_object["userInfo"]["player"]
    player["uid"], player["level"], player["cash"] = uid or next(UIDS), level, cash
    player["xp"] = required_xp(level)
    player["energy"], player["energyMax"] = energy, 100
    player["lastEnergyCheck"] = time.time()  # replenish_energy adds nothing
    user_object["userInfo"]["world"]["resources"]["energy"] = energy
    player["inventory"] = {"items": dict(items or {})}
    user_object["userInfo"]["world"]["objects"].extend(copy.deepcopy(list(objects)))
    user_object.setdefault("experiments", {}).update(experiments or {})
    return new_save(server, user_object=user_object, quests=list(quests), fleets={}, battle=None, population=None)


def login(client):
    answers = batch(client, ("UserService.initUser", [{}]))
    assert answers[0]["errorType"] == 0
    return answers[0]["data"]


def act(step, args, object_id=NB_ID):
    """TWorldState.signedWorldAction(step, ...args): [step, the building's save object, [args]]."""
    return ("WorldService.performAction",
            [step, {"id": object_id, "position": "30,30,0", "itemName": "Neighborhood"}, args])


def get_info(object_id=NB_ID):
    return act("NeighborhoodInfo", [{"id": object_id}], object_id)


def add(house_id, block, name=H01["name"]):
    return act("addItem", [{"id": house_id, "position": "40,40,0", "itemName": name}, {"block": block}])


def remove(house_id, block, position="52,53,0", name=H01["name"]):
    return act("removeItem", [{"id": house_id, "position": position, "itemName": name}, {"block": block}])


def harvest(ids):
    return act("harvest", [list(ids)])


def objects_of(save):
    return save["user_object"]["userInfo"]["world"]["objects"]


def nb_of(save, object_id=NB_ID):
    return next(o for o in objects_of(save) if o["id"] == object_id)


def world_house(save, house_id):
    return next((o for o in objects_of(save) if o["id"] == house_id), None)


def block_ids(save, block):
    return [h["id"] for h in nb_of(save).get("blocks", {}).get("block%d" % block, [])]


def player_of(save):
    return save["user_object"]["userInfo"]["player"]


def resources_of(save):
    return save["user_object"]["userInfo"]["world"]["resources"]


def quest_of(save, name):
    return next((q for q in save["quests"] if q["name"] == name), None)


def open_quest(name):
    count = len(QUEST[name].find("tasks").findall("task"))
    return {"name": name, "complete": False, "expired": False, "progress": [0] * count, "completedTasks": 0}


# ---- the flag ----------------------------------------------------------------------------------------------------

def test_the_flag_is_off_by_default_and_turned_on_by_its_option(monkeypatch):
    assert init_settings.neighborhood is False
    monkeypatch.setattr(init_settings, "neighborhood", False)  # restored after the test
    monkeypatch.setattr(sys, "argv", ["empires-server.py", "--neighborhood"])
    init_settings.read_ops()
    assert init_settings.neighborhood is True


def test_the_other_flags_still_work_with_it(monkeypatch):
    """read_ops lists every flag in its global line and its getopt list: adding one must not drop another."""
    for name in ("mayhem", "worldgames", "lefactory", "defensetower", "neighborhood"):
        monkeypatch.setattr(init_settings, name, False)
    monkeypatch.setattr(sys, "argv", ["empires-server.py", "--mayhem", "--worldgames", "--lefactory",
                                      "--defensetower", "--neighborhood"])
    init_settings.read_ops()
    assert [init_settings.mayhem, init_settings.worldgames, init_settings.lefactory, init_settings.defensetower,
            init_settings.neighborhood] == [True] * 5


def test_the_facts_the_module_relies_on_are_in_the_game_data():
    """BB24 and its stages, the stage machine, the crew and the quests, from the XML."""
    nb = ITEMS["BB24"]
    assert (nb.get("name"), nb.get("className"), nb.get("buyable"), nb.get("limit"), nb.get("crewTemplate")) == \
        ("Neighborhood", "Neighborhood", "true", "1", "neighborhood")
    assert nb.find("cost").get("coins") == "75000" and nb.findtext("requiredLevel") == "18"
    assert nb.find("requiredExperiment").attrib == {"name": "empire_neighborhood_master", "variants": "3"}
    assert neighborhood.EXPERIMENTS == {"empire_neighborhood_master": 3} and neighborhood.MIN_LEVEL == 18
    machine = MACHINES["NeighborhoodStateMachine"]
    assert machine.get("builtState") == "20"  # NeighborhoodHelper.NEIGHBORHOOD_BUILD_STATE
    stages = {s.get("stateName"): (s.get("className"), s.get("blocks"), s.get("partsFrom"))
              for s in machine.iter("state") if s.get("blocks")}
    assert stages == {"20": ("NeighborhoodDialog", "1", "NeighborhoodParts1"),
                      "21": ("NeighborhoodDialog", "2", "NeighborhoodParts2"),
                      "22": ("NeighborhoodDialog", "3", None)}
    assert [ITEMS[c].get("name") for c in ("BB25", "BB26")] == ["NeighborhoodParts1", "NeighborhoodParts2"]
    template = XML.find("crewCostTemplates")
    assert [t.get("slotcost") for t in template if t.get("crew") == "neighborhood"] == [str(CREW_COST)]
    crew = next(t for t in XML.find("crewTemplates") if t.get("crew") == "neighborhood")
    assert len(crew.findall("position")) == NUM_CREW and crew.get("numUnbuyableSlots") is None
    assert (neighborhood.NUM_SLOTS, neighborhood.NUM_CREW, neighborhood.BONUS) == (NUM_SLOTS, NUM_CREW, (5, 7, 10))
    gift = QUEST["QNBHD0"]
    assert gift.get("activateExperimentNeeded") == "empire_neighborhood_master"
    assert gift.find("requires").attrib == {"type": "level", "count": "18"}
    assert gift.find("reward").attrib == {"type": "item", "item": "BB24", "count": "1"}
    assert [t.get("action") for t in QUEST["QNBHD2"].find("tasks")] == ["neighborhoodHouses", "blockUnlocked"]


# ---- flag off: nothing changes -----------------------------------------------------------------------------------

def test_a_server_without_the_flag_changes_nothing_at_login(server, login_clock):
    """The same save logs in twice, once with neighborhood doing its work and once with it taken out of the login:
    with the flag off the saves and the answers are equal, and neither the experiment nor a quest is in them."""
    runs = []
    for module_works in (True, False):
        with pytest.MonkeyPatch.context() as patch:
            if not module_works:
                patch.setattr(neighborhood, "update_neighborhood", lambda *args: None)
            client, sid = make_save(server, level=18, uid=897_100_000_001,
                                    objects=[neighborhood_object(blocks={1: [house(770101)]})])
            runs.append((login(client), stored(server, sid)))
    (data, save), (without_data, without_save) = runs

    def stable(user):  # the id of the player and the neighbours differ from login to login
        user = copy.deepcopy(user)
        user["userInfo"]["player"].pop("uid"), user.pop("neighbors")
        user["userInfo"]["player"].pop("lastEnergyCheck")
        user.pop("leaderboards", None)  # in the answer only: scores by the ids of the player and the neighbours
        return user

    assert stable(data) == stable(without_data)
    assert stable(save["user_object"]) == stable(without_save["user_object"])
    assert save["quests"] == without_save["quests"]
    assert "empire_neighborhood_master" not in data["experiments"]
    assert not [q for q in save["quests"] if q["name"].startswith("QNBHD")]
    assert "harvest_info" not in nb_of(save)


def test_without_the_flag_the_four_steps_change_nothing_in_the_building(server):
    """Flag off the steps take the generic path: no block appears, no house moves, nothing is paid."""
    client, sid = make_save(server, objects=[neighborhood_object(), house(770101), house(770102)])
    before = stored(server, sid)

    answers = batch(client, get_info(), add(770101, 1), remove(770102, 1))
    batch(client, harvest([770101]))  # the generic path can not read the id array: the call fails and is undone

    assert [a["errorType"] for a in answers] == [0] * 3
    after = stored(server, sid)
    assert "blocks" not in nb_of(after)
    assert world_house(after, 770101) == world_house(before, 770101)
    assert player_of(after)["xp"] == player_of(before)["xp"] and resources_of(after) == resources_of(before)


def test_without_the_flag_a_crew_place_is_not_paid_and_the_crew_request_still_answers(server):
    """The generic staffPosition step is unchanged (no cash); the crew request for the neighborhood template, which
    has no numUnbuyableSlots, no longer ends in a KeyError."""
    client, sid = make_save(server, objects=[neighborhood_object()])

    answers = batch(client, ("WorldService.performAction", ["staffPosition",
                                                            {"id": NB_ID, "position": "30,30,0",
                                                             "itemName": "Neighborhood"}, [{"index": 0}]]),
                    ("RequestService.crewRequest", [[111, 222], NB_ID, "Neighborhood", "crew"]))

    assert [a["errorType"] for a in answers] == [0, 0]
    save = stored(server, sid)
    assert player_of(save)["cash"] == 100
    assert nb_of(save)["crewInfo"] == ["-1", "111", "222"]


# ---- login -------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("level,started", [(17, False), (18, True)])
def test_login_sets_the_experiment_and_the_gift_quest_follows_by_level(server, on, level, started):
    """QNBHD0: level 18, empire_neighborhood_master == 3, autoComplete, rewards BB24; its sequel QNBHD1 follows."""
    client, sid = make_save(server, level=level)

    data = login(client)

    assert data["experiments"]["empire_neighborhood_master"] == 3
    save = stored(server, sid)
    assert bool(quest_of(save, "QNBHD0")) == started
    assert player_of(save)["inventory"]["items"].get("BB24", 0) == started
    assert bool(quest_of(save, "QNBHD1")) == started
    if started:
        assert quest_of(save, "QNBHD0")["complete"] is True and quest_of(save, "QNBHD1")["complete"] is False


def test_the_gift_quest_starts_even_with_many_open_quests(server, on):
    """The quest engine keeps at most 20 quests open and skips a new one; the module starts QNBHD0 itself."""
    names = [q.get("name") for q in QUESTS.iter("quest") if q.find("tasks") is not None
             and q.find("tasks").find("task") is not None and q.find("tasks").find("task").get("action") == "place"
             and not q.get("name").startswith("QNBHD")][:25]
    assert len(names) == 25
    client, sid = make_save(server, level=18, quests=[open_quest(n) for n in names])

    login(client)

    save = stored(server, sid)
    assert quest_of(save, "QNBHD0")["complete"] is True
    assert player_of(save)["inventory"]["items"]["BB24"] == 1


def test_the_houses_inside_count_for_the_population(server):
    """NeighborhoodDialogState.enter adds the workers of every house in blocks: a house inside counts as one on the
    island (session population, which the 'population' quest tasks read)."""
    objects = [neighborhood_object(blocks={1: [house(770101)], 2: [house(770102, H03)]})]
    client, sid = make_save(server, objects=objects)
    others, _ = make_save(server, objects=[])
    login(others)
    base = stored(server, _)["population"]

    login(client)

    assert stored(server, sid)["population"] == base + H01["workers"] + H03["workers"]


# ---- NeighborhoodInfo --------------------------------------------------------------------------------------------

def test_the_info_answer_is_the_object_with_blocks_crew_slot_and_harvest_info(server, on):
    """What setupUI / populateCard / getEnergyCost read: blocks.blockN, crewInfo, slot_unlocked, harvest_info[id]
    {id, coins, xp, energy, duration (-1 when harvestable), lastUpdated}; and what resetTimer reads from the building:
    itemName and state."""
    waiting_since = (NOW - 600) * 1000
    ready, waiting = house(770101, H01, "9", waiting_since), house(770102, H03, "8", waiting_since)
    client, sid = make_save(server, objects=[neighborhood_object("21", blocks={1: [ready], 2: [waiting]},
                                                                crew=["a", "b"])])

    answers = batch(client, get_info())

    data = answers[0]["data"]
    assert answers[0]["errorType"] == 0
    assert (data["id"], data["itemName"], data["state"]) == (NB_ID, "Neighborhood", "21")
    assert data["crewInfo"] == ["a", "b"] and data["slot_unlocked"] is False
    assert [h["id"] for h in data["blocks"]["block1"]] == [770101]
    assert [h["id"] for h in data["blocks"]["block2"]] == [770102] and data["blocks"]["block3"] == []
    assert data["blocks"]["block2"][0]["state"] == "8"  # the whole house: GMNeighborhoodRemove places it from this
    assert data["harvest_info"]["770101"] == {"id": 770101, "coins": H01["coins"], "xp": H01["xp"],
                                              "energy": H01["energy"], "duration": -1, "lastUpdated": waiting_since}
    assert data["harvest_info"]["770102"] == {"id": 770102, "coins": H03["coins"], "xp": H03["xp"],
                                              "energy": H03["energy"], "duration": H03["maturing"],
                                              "lastUpdated": waiting_since}


def test_a_maturing_house_whose_time_has_passed_is_harvestable_in_the_info(server, on):
    """click_next_state lets the automatic steps run on the next click: state 8 (maturing, 1h) is state 9 once the hour
    is over, and the hour counts from lastUpdated."""
    started = (NOW - seconds(H01["maturing"]) - 5) * 1000
    client, sid = make_save(server, objects=[neighborhood_object(blocks={1: [house(770101, H01, "8", started)]})])

    entry = batch(client, get_info())[0]["data"]["harvest_info"]["770101"]

    assert entry["duration"] == -1
    assert entry["lastUpdated"] == started + seconds(H01["maturing"]) * 1000


def test_the_info_of_a_building_that_is_not_finished_is_the_plain_answer(server, on):
    client, sid = make_save(server, objects=[neighborhood_object("13")])

    answers = batch(client, get_info(), get_info(881999))

    assert [a["data"] for a in answers] == [{"id": NB_ID}, {"id": 881999}]


def test_the_stored_blocks_come_back_with_the_island_at_the_next_login(server, on):
    """NeighborhoodDialogState.enter reads blocks (and resetTimer harvest_info) from the loaded world object: both have
    to survive F5."""
    client, sid = make_save(server, objects=[neighborhood_object(blocks={1: [house(770101)]}), house(770102)])
    batch(client, add(770102, 1))

    data = login(client)

    (nb,) = [o for o in data["userInfo"]["world"]["objects"] if o["id"] == NB_ID]
    assert [h["id"] for h in nb["blocks"]["block1"]] == [770101, 770102]
    assert set(nb["harvest_info"]) == {"770101", "770102"}
    assert not [o for o in data["userInfo"]["world"]["objects"] if o["id"] in (770101, 770102)]


# ---- addItem / removeItem ----------------------------------------------------------------------------------------

def test_adding_a_house_takes_it_off_the_island_into_the_block(server, on):
    """GMNeighborhoodAdd.doHandleClick: TNeighborhoodAdd, then the house is removed from the world; no coins, no energy
    change."""
    inside = house(770101, H01, "8", (NOW - 100) * 1000, "44,45,0", check_state={"1": {"x": 1}})
    client, sid = make_save(server, objects=[neighborhood_object(), inside])
    before = stored(server, sid)

    answers = batch(client, add(770101, 1))

    save = stored(server, sid)
    assert world_house(save, 770101) is None
    assert nb_of(save)["blocks"]["block1"] == [inside]  # the whole object, with its state and timer
    assert [h["id"] for h in answers[0]["data"]["blocks"]["block1"]] == [770101]
    assert answers[0]["data"]["id"] == NB_ID
    assert resources_of(save) == resources_of(before) and player_of(save)["cash"] == 100
    assert player_of(save)["xp"] == player_of(before)["xp"] and player_of(save)["energy"] == 40


def test_a_stage_opens_that_many_blocks(server, on):
    """NeighborhoodDialog m_blocks = the state's blocks (1, 2, 3): the tabs of the other blocks are locked."""
    houses = [house(770101 + i) for i in range(3)]
    objects = [neighborhood_object("20")] + houses
    client, sid = make_save(server, objects=objects)

    batch(client, add(770101, 2), add(770102, 3), add(770103, 0), add(770103, 4))
    assert [block_ids(stored(server, sid), b) for b in (1, 2, 3)] == [[], [], []]

    other, other_sid = make_save(server, objects=[neighborhood_object("21")] + houses)
    batch(other, add(770101, 2), add(770102, 3))
    assert [block_ids(stored(server, other_sid), b) for b in (1, 2, 3)] == [[], [770101], []]

    last, last_sid = make_save(server, objects=[neighborhood_object("22")] + houses)
    batch(last, add(770101, 2), add(770102, 3), add(770103, 1))
    assert [block_ids(stored(server, last_sid), b) for b in (1, 2, 3)] == [[770103], [770101], [770102]]


def test_block_one_holds_four_houses_until_the_fifth_slot_is_unlocked_by_the_crew(server, on):
    """setupUI: card5 is shown in block 1 only if slot_unlocked, in the other blocks always."""
    houses = [house(770101 + i) for i in range(6)]
    client, sid = make_save(server, objects=[neighborhood_object("21")] + houses)
    batch(client, *[add(770101 + i, 1) for i in range(5)])
    assert block_ids(stored(server, sid), 1) == [770101, 770102, 770103, 770104]

    other, other_sid = make_save(server, objects=[neighborhood_object("21", crew=["1", "2", "3"])] + houses)
    batch(other, *[add(770101 + i, 1) for i in range(6)])
    assert block_ids(stored(server, other_sid), 1) == [770101 + i for i in range(5)]

    third, third_sid = make_save(server, objects=[neighborhood_object("21")] + houses)
    batch(third, *[add(770101 + i, 2) for i in range(6)])
    assert block_ids(stored(server, third_sid), 2) == [770101 + i for i in range(5)]


def test_only_a_built_house_goes_in(server, on):
    """canBeSelected: type building, subtype residential, isBuilt (state >= builtState and not a buildingState)."""
    machine = MACHINES["DefaultHouseStateMachine"]
    built_state = int(machine.get("builtState"))
    building_state = next(s.get("stateName") for s in machine.iter("state") if s.get("buildingState") == "true"
                          and int(s.get("stateName")) > built_state)
    farm = next(i for i in XML.find("items").findall("item") if i.get("type") == "building"
                and i.get("subtype") not in ("residential", None) and i.find("stateMachineValues") is not None)
    objects = [neighborhood_object(), house(770101, H01, str(built_state - 1)), house(770102, H01, building_state),
               house(770103, H01, str(built_state)), house(770104, H01, "9"),
               {"id": 770105, "itemName": farm.get("name"), "position": "60,60,0", "referenceItem": None,
                "state": "9"}]
    client, sid = make_save(server, objects=objects)

    batch(client, *[add(770101 + i, 1) for i in range(5)], add(770999, 1))

    save = stored(server, sid)
    assert block_ids(save, 1) == [770103, 770104]
    assert {770101, 770102, 770105} <= {o["id"] for o in objects_of(save)}


def test_adding_to_a_building_that_is_not_finished_changes_nothing(server, on):
    client, sid = make_save(server, objects=[neighborhood_object("19"), house(770101)])

    batch(client, add(770101, 1))

    save = stored(server, sid)
    assert world_house(save, 770101) is not None and "blocks" not in nb_of(save)


def test_removing_a_house_puts_it_back_where_the_player_placed_it(server, on):
    """GMNeighborhoodRemove: the house keeps its id, state and timer (GameDataComponent.<init> reads m_object), the
    new position comes from getSaveObject ("x,y,direction"); no TDecorationPlace, so nothing is charged."""
    inside = house(770101, H01, "8", (NOW - 100) * 1000, "44,45,0")
    staying = house(770102)
    client, sid = make_save(server, objects=[neighborhood_object(blocks={1: [inside, staying]})])

    answers = batch(client, remove(770101, 1, "52,53,2"))

    save = stored(server, sid)
    assert block_ids(save, 1) == [770102]
    assert world_house(save, 770101) == dict(inside, position="52,53,2")
    assert [h["id"] for h in answers[0]["data"]["blocks"]["block1"]] == [770102]
    assert player_of(save)["cash"] == 100 and resources_of(save)["coins"] == INIT_USER["userInfo"]["world"]["resources"]["coins"]


def test_removing_a_house_that_is_not_inside_changes_nothing(server, on):
    client, sid = make_save(server, objects=[neighborhood_object(blocks={1: [house(770101)]}), house(770102)])

    answers = batch(client, remove(770102, 1), remove(770999, 1))

    assert [a["errorType"] for a in answers] == [0, 0]
    save = stored(server, sid)
    assert block_ids(save, 1) == [770101] and world_house(save, 770102) is not None


# ---- harvest -----------------------------------------------------------------------------------------------------

def run_harvest(server, objects, ids, energy=40, send=None):
    client, sid = make_save(server, objects=objects, energy=energy)
    before = stored(server, sid)
    answers = batch(client, harvest(ids) if send is None else send)
    return answers, before, stored(server, sid), sid


def test_harvesting_pays_coins_xp_and_energy_and_restarts_the_houses(server, on):
    ready_a, ready_b = house(770101, H01, "9"), house(770102, H03, "9")
    waiting = house(770103, H01, "8", (NOW - 60) * 1000)
    unlisted = house(770104, H01, "9")
    objects = [neighborhood_object(blocks={1: [ready_a, waiting], 2: [ready_b, unlisted]}) ]
    objects[0]["state"] = "21"

    answers, before, save, _ = run_harvest(server, objects, [770101, 770102, 770103])

    paid = [H01, H03]
    assert answers[0]["errorType"] == 0
    assert resources_of(save)["coins"] == resources_of(before)["coins"] + sum(c["coins"] for c in paid)
    assert player_of(save)["xp"] == player_of(before)["xp"] + sum(c["xp"] for c in paid)
    assert player_of(save)["energy"] == 40 + sum(c["energy"] for c in paid)
    assert resources_of(save)["energy"] == 40 + sum(c["energy"] for c in paid)
    blocks = nb_of(save)["blocks"]
    for harvested in (blocks["block1"][0], blocks["block2"][0]):  # state 10 pays, then maturing (8) from now on
        assert (harvested["state"], harvested["lastUpdated"]) == ("8", NOW * 1000)
    assert blocks["block1"][1] == waiting  # not ready: untouched, although the client listed it
    assert blocks["block2"][1] == unlisted  # ready but not in the request
    assert answers[0]["data"]["harvest_info"]["770101"]["duration"] == H01["maturing"]
    assert answers[0]["data"]["harvest_info"]["770104"]["duration"] == -1


def test_a_second_harvest_of_the_same_houses_pays_nothing(server, on):
    client, sid = make_save(server, objects=[neighborhood_object(blocks={1: [house(770101)]})])
    batch(client, harvest([770101]))
    once = stored(server, sid)

    batch(client, harvest([770101]), harvest([770101]))

    assert resources_of(stored(server, sid)) == resources_of(once)
    assert player_of(stored(server, sid))["xp"] == player_of(once)["xp"]


def test_without_the_energy_nothing_is_harvested(server, on):
    """checkResourceAmount("energy", sum): energy + (-1 per house) must stay >= 0, else the client opens the energy
    shop and sends nothing; the server does the same."""
    objects = [neighborhood_object(blocks={1: [house(770101), house(770102)]})]

    _, before, save, _ = run_harvest(server, objects, [770101, 770102], energy=1)
    assert resources_of(save) == resources_of(before)
    assert nb_of(save)["blocks"]["block1"][0]["state"] == "9"

    _, _, exact, _ = run_harvest(server, objects, [770101, 770102], energy=2)
    assert player_of(exact)["energy"] == 0 and nb_of(exact)["blocks"]["block1"][0]["state"] == "8"


@pytest.mark.parametrize("block", [1, 2, 3])
def test_a_full_block_pays_its_coin_bonus(server, on, block):
    """int(bonusInfo[block - 1] * coins of the block / 100) for a block with five houses (the crew opens slot 5 of
    block 1); the coins of 3 * 540 + 2 * 80 = 1780 make the 7% bonus of block 2 124.6: cut to 124, not rounded."""
    houses = [house(770101 + i, H03) for i in range(3)] + [house(770104 + i, H01) for i in range(2)]
    coins = 3 * H03["coins"] + 2 * H01["coins"]
    obj = neighborhood_object("22", blocks={block: houses}, crew=["1", "2", "3"])
    answers, before, save, _ = run_harvest(server, [obj], [h["id"] for h in houses])

    bonus = BONUS[block] * coins // 100
    assert bonus == int(BONUS[block] * coins / 100) and bonus > 0 and (block != 2 or bonus == 124)
    assert resources_of(save)["coins"] == resources_of(before)["coins"] + coins + bonus
    assert player_of(save)["energy"] == 40 - 5


def test_a_block_that_is_not_full_pays_no_bonus(server, on):
    houses = [house(770101 + i, H01) for i in range(4)]
    obj = neighborhood_object("22", blocks={3: houses}, crew=["1", "2", "3"])

    _, before, save, _ = run_harvest(server, [obj], [h["id"] for h in houses])

    assert resources_of(save)["coins"] == resources_of(before)["coins"] + 4 * H01["coins"]


def test_the_bonus_counts_only_the_houses_that_were_harvested(server, on):
    """The client's bonus is the change of the player's coins while its block is processed: a full block with only
    two harvestable houses pays the bonus of those two."""
    houses = [house(770101), house(770102)] + [house(770103 + i, H01, "8", (NOW - 60) * 1000) for i in range(3)]
    obj = neighborhood_object("21", blocks={2: houses})

    _, before, save, _ = run_harvest(server, [obj], [h["id"] for h in houses])

    coins = 2 * H01["coins"]
    assert resources_of(save)["coins"] == resources_of(before)["coins"] + coins + int(BONUS[2] * coins / 100)


def test_each_block_gets_the_bonus_of_its_own_coins(server, on):
    """onHarvestFinal measures the coins block by block: a full block 2 next to two harvested houses of block 1."""
    block_one = [house(770101, H03), house(770102, H03)]
    block_two = [house(770103 + i, H01) for i in range(5)]
    obj = neighborhood_object("21", blocks={1: block_one, 2: block_two})

    _, before, save, _ = run_harvest(server, [obj], [h["id"] for h in block_one + block_two])

    coins = 2 * H03["coins"] + 5 * H01["coins"]
    bonus = int(BONUS[2] * 5 * H01["coins"] / 100)
    assert bonus > 0 and resources_of(save)["coins"] == resources_of(before)["coins"] + coins + bonus


def test_the_ids_can_come_as_a_mixed_array_with_the_checksum(server, on):
    """addChecksumToParams sets .ch on every argument, an Array included: AMF carries it as a mixed array."""
    obj = neighborhood_object(blocks={1: [house(770101), house(770102)]})
    ids = pyamf.MixedArray({0: 770101, 1: 770102, "ch": "0123456789abcdef"})

    answers, before, save, _ = run_harvest(server, [obj], None, send=act("harvest", [ids]))

    assert resources_of(save)["coins"] == resources_of(before)["coins"] + 2 * H01["coins"]


# ---- crew --------------------------------------------------------------------------------------------------------

def staff(index=0):
    return ("WorldService.performAction", ["staffPosition", {"id": NB_ID, "position": "30,30,0",
                                                             "itemName": "Neighborhood"}, [{"index": index}]])


def test_buying_crew_places_takes_three_cash_each_and_the_third_opens_the_slot(server, on):
    """CrewManager.buyCrewSlot: the client takes CREW_COST (3) cash per place and sends staffPosition (the cost is not
    sent, the server takes it from crewCostTemplate neighborhood); slot_unlocked once NUM_CREW (3) places are filled."""
    client, sid = make_save(server, objects=[neighborhood_object()], cash=10)

    batch(client, staff(0), staff(1))
    two = stored(server, sid)
    assert player_of(two)["cash"] == 10 - 2 * CREW_COST and len(nb_of(two)["crewInfo"]) == 2
    assert batch(client, get_info())[0]["data"]["slot_unlocked"] is False

    batch(client, staff(2))
    three = stored(server, sid)
    assert player_of(three)["cash"] == 10 - 3 * CREW_COST and len(nb_of(three)["crewInfo"]) == NUM_CREW
    assert batch(client, get_info())[0]["data"]["slot_unlocked"] is True


def test_a_crew_place_without_the_cash_is_not_added(server, on):
    client, sid = make_save(server, objects=[neighborhood_object(crew=["x"])], cash=CREW_COST - 1)

    batch(client, staff(1))

    save = stored(server, sid)
    assert player_of(save)["cash"] == CREW_COST - 1 and nb_of(save)["crewInfo"] == ["x"]


def test_crew_asked_from_friends_fills_the_places_without_cash(server, on):
    """RequestCrewDialog -> crewRequest: the places are filled with the friends (up to the template's 3 positions)."""
    client, sid = make_save(server, objects=[neighborhood_object()])

    answers = batch(client, ("RequestService.crewRequest", [[111, 222, 333, 444], NB_ID, "Neighborhood", "crew"]))

    assert answers[0]["errorType"] == 0
    save = stored(server, sid)
    assert nb_of(save)["crewInfo"] == ["111", "222", "333"] and player_of(save)["cash"] == 100
    assert batch(client, get_info())[0]["data"]["slot_unlocked"] is True


# ---- quests ------------------------------------------------------------------------------------------------------

def test_filling_the_block_and_staffing_it_finish_feeling_neighborly(server, on):
    """QNBHD2: neighborhoodHouses (4) and blockUnlocked (1) are server computed (the client has no such task); the
    reward is MA4 and the sequel QNBHD3 follows."""
    reward = QUEST["QNBHD2"].find("reward").attrib
    assert reward == {"type": "item", "item": "MA4", "count": "1"}
    houses = [house(770101 + i) for i in range(4)]
    client, sid = make_save(server, objects=[neighborhood_object("21")] + houses, cash=10, level=18,
                            quests=[open_quest("QNBHD2")], experiments=neighborhood.EXPERIMENTS)

    batch(client, *[add(770101 + i, 1) for i in range(3)])
    save = stored(server, sid)
    assert quest_of(save, "QNBHD2")["progress"] == [3, 0] and quest_of(save, "QNBHD2")["complete"] is False

    batch(client, add(770104, 1), staff(0), staff(1))
    save = stored(server, sid)
    assert quest_of(save, "QNBHD2")["progress"] == [4, 0] and quest_of(save, "QNBHD2")["complete"] is False

    answers = batch(client, staff(2))
    save = stored(server, sid)
    assert quest_of(save, "QNBHD2")["progress"] == [4, 1] and quest_of(save, "QNBHD2")["complete"] is True
    assert player_of(save)["inventory"]["items"]["MA4"] == 1
    assert quest_of(save, "QNBHD3") is not None
    assert any(q["name"] == "QNBHD2" for q in answers[0]["metadata"]["QuestComponent"])


def test_houses_in_every_block_count_for_the_quest(server, on):
    client, sid = make_save(server, objects=[neighborhood_object("21")] + [house(770101 + i) for i in range(4)],
                            quests=[open_quest("QNBHD2")])

    batch(client, add(770101, 1), add(770102, 1), add(770103, 2), add(770104, 2))

    assert quest_of(stored(server, sid), "QNBHD2")["progress"][0] == 4


def test_houses_already_inside_count_at_login(server, on):
    obj = neighborhood_object(blocks={1: [house(770101 + i) for i in range(4)]}, crew=["1", "2", "3"])
    client, sid = make_save(server, objects=[obj], quests=[open_quest("QNBHD2")])

    login(client)

    assert quest_of(stored(server, sid), "QNBHD2")["complete"] is True


# ---- the stages and their parts ----------------------------------------------------------------------------------

def set_state(object_id=NB_ID):
    return ("WorldService.performAction", ["setState", {"id": object_id, "position": "30,30,0",
                                                        "itemName": "Neighborhood"},
                                           [{"referenceItem": None, "cancel": False}]])


@pytest.mark.parametrize("state,parts_code,next_state", [("20", "BB25", "21"), ("21", "BB26", "22")])
def test_leaving_a_stage_takes_the_parts_of_its_parts_item(server, on, state, parts_code, next_state):
    """PartsGather.onFinishClick removes requiredCount of each slot's part; the stage's partsFrom item has the parts
    (BB25 B655..B658, BB26 B659..B662) and countv1 per part for a player who is in no parts experiment
    (PartsBuildingItem.getPartCountForIndex)."""
    parts = ITEMS[parts_code].findall("part")
    assert len(parts) == 4
    counts = {p.get("code"): int(p.get("countv1")) for p in parts}
    items = {code: count + 2 for code, count in counts.items()}
    client, sid = make_save(server, objects=[neighborhood_object(state)], items=items)

    batch(client, set_state())

    save = stored(server, sid)
    assert nb_of(save)["state"] == next_state
    assert player_of(save)["inventory"]["items"] == {code: 2 for code in counts}


def test_the_parts_count_follows_the_parts_experiment(server, on):
    """BB25's partsExperiment empire_buildable_neighborhood_parts_2: at variant 2 the counts are countv2."""
    parts = ITEMS["BB25"].findall("part")
    assert ITEMS["BB25"].findtext("partsExperiment") == "empire_buildable_neighborhood_parts_2"
    counts = {p.get("code"): int(p.get("countv2")) for p in parts}
    assert counts != {p.get("code"): int(p.get("countv1")) for p in parts}
    items = {code: count + 1 for code, count in counts.items()}
    client, sid = make_save(server, objects=[neighborhood_object("20")], items=items,
                            experiments={"empire_buildable_neighborhood_parts_2": 2})

    batch(client, set_state())

    assert player_of(stored(server, sid))["inventory"]["items"] == {code: 1 for code in counts}


def test_a_stage_without_all_the_parts_keeps_them(server, on):
    """Player.removeInventoryItem removes only if the inventory has at least the count."""
    parts = ITEMS["BB25"].findall("part")
    items = {p.get("code"): int(p.get("countv1")) - 1 for p in parts}
    client, sid = make_save(server, objects=[neighborhood_object("20")], items=dict(items))

    batch(client, set_state())

    assert player_of(stored(server, sid))["inventory"]["items"] == items



def test_a_click_on_the_last_stage_keeps_the_parts(server, on):
    """State 22 (3 blocks) has className NeighborhoodDialog, clickNext 22 and no partsFrom: no parts are taken."""
    state = machine_state("NeighborhoodStateMachine", 22)
    assert (state.get("className"), state.get("clickNext"), state.get("partsFrom")) == ("NeighborhoodDialog", "22",
                                                                                         None)
    items = {p.get("code"): 9 for code in ("BB25", "BB26") for p in ITEMS[code].findall("part")}
    client, sid = make_save(server, objects=[neighborhood_object("22")], items=dict(items))

    answers = batch(client, set_state())

    save = stored(server, sid)
    assert answers[0]["errorType"] == 0
    assert nb_of(save)["state"] == "22"
    assert player_of(save)["inventory"]["items"] == items

DIALOGS = os.path.join(HERE, "..", "assets", "sol_assets_octdict", "assets", "displays", "dialogs")
# what PartsGather.onLoadComplete / updateElements / updateSlots read from the loaded window (class PartsDialog)
PARTS_WINDOW_NAMES = ["PartsDialog", "buyAll_bt", "back_bt", "slots_mc", "card_mc_1", "card_mc_2", "card_mc_3",
                      "card_mc_4", "exit_bt", "title_tf", "description_tf", "instructions_tf", "percent_tf",
                      "itemName_tf", "count_tf", "ask_bt", "buy_bt", "checklistIcon_mc", "cashIcon_mc",
                      "empirePoints_mc", "discount_mc", "unitCard_mc", "upgrades_mc", "bigIcon"]


def test_the_missing_parts_window_is_served_by_a_parts_window_with_all_the_fields(server):
    """BuildingPartsGather.assetUrl = dialogs/<buildingPartsDialog>.swf = PU_NeighborhoodParts.swf (BB25, BB26), which
    is not in the assets; the stand-in has the class and every field name the client reads from the window."""
    import zlib
    assert ITEMS["BB25"].get("buildingPartsDialog") == ITEMS["BB26"].get("buildingPartsDialog") == "PU_NeighborhoodParts"
    assert not os.path.exists(os.path.join(DIALOGS, "PU_NeighborhoodParts.swf"))
    target = os.path.join(DIALOGS, "WeaponCenter_PartsGather.swf")
    with open(target, "rb") as f:
        stand_in = f.read()
    assert stand_in[:3] == b"CWS"
    body = zlib.decompress(stand_in[8:])
    assert [name for name in PARTS_WINDOW_NAMES if name.encode() not in body] == []

    for prefix in ("/nullassets/", "/assets/"):
        response = server.test_client().get(prefix + "displays/dialogs/PU_NeighborhoodParts.swf")
        assert response.status_code == 200 and response.data == stand_in
