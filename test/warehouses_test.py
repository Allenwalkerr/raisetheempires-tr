"""Unit Warehouses (warehouses.py), end to end through the AMF gateway where the client sends calls.

Expected values come from the client (assets/ZGame.109338.swf, read with turkce/araclar/abc.py) and from the XML read
here with ElementTree; the ones that have a client method behind them name it:
- TWarehouseAdd.<init>/perform: performAction step "add", the third parameter [{item: unit code, itemid: the unit's
  object id (0 for a unit that has none yet), facid: the id of the place it comes out of or -1, source (only when
  > 0): MarketEvent.SOURCE_STORE 1, SOURCE_INVENTORY 2, SOURCE_BUILDING 3}]; the target is the warehouse's save object;
- TUnitPlaceFromWarehouse.<init>/perform: step "placeFromWarehouse", the target is the NEW unit's save object (id 0),
  the third parameter [{warehouseIdNum}];
- WarehouseComponent.<init>: the warehouse's world object carries "items" {code: n} and "tier" (1 when missing), the
  capacity of tier t is warehouseTiersAsArray[t - 1] (getCapacityAtTier), atLimit is the unit count >= the capacity;
- WarehouseHoverManager.update / GameItem.isUnit: a warehouse takes the units of its own warehouseType;
  objectValidForStorage: only a unit that is not in a fleet or a market;
- GMObjectPlace.placeItem: SOURCE_INVENTORY takes one from the inventory, SOURCE_STORE buys the unit;
- SimpleClickBuildingState.shouldSendSetStateTransaction: a building's unit that goes into a warehouse sends no
  setState, so the server has to do that click;
- WarehouseUnitScreen.getMoreButtonClick: the upgrade is warehouseUpgradesAsArray[tier - 1], WarehouseDialogState.
  onUpgraded sends setState with that item's code, PartsGather.onFinishClick takes the parts (countv1 without the
  experiment), WarehouseComponent.onUpgraded raises the tier."""
import copy
import itertools
import os
import sys
import xml.etree.ElementTree as ET

import pytest

import bot_empires
import event_buildings
import init_settings
import logger
import quest_trees
import warehouses
from session_layer_test import INIT_USER, batch, new_save, stored

empires_server = __import__('empires-server')

HERE = os.path.dirname(__file__)
XML = ET.parse(os.path.join(HERE, "..", "assets", "29oct2012", "gameSettings_with_fixes.xml")).getroot()
QUESTS = ET.parse(os.path.join(HERE, "..", "assets", "29oct2012", "questSettings_with_fixes.xml")).getroot()
ITEMS = {i.get("code"): i for i in XML.find("items").findall("item")}
QUEST = {q.get("name"): q for q in QUESTS.iter("quest")}
AIR, NAVY, ARMY = "WHS1", "WHN1", "WHA1"
AIR_UNIT, NAVY_UNIT, ARMY_UNIT, ARMY_CASH_UNIT = "SK6", "U49", "U01", "SK4"
WH_ID, WH2_ID, MARKET_ID, BARRACKS_ID = 884001, 884002, 884003, 884004
SOURCE_STORE, SOURCE_INVENTORY, SOURCE_BUILDING = 1, 2, 3  # MarketEvent.<cinit>
UIDS = itertools.count(885_000_000_001)
unit_ids = itertools.count(884_100)


def name(code):
    return ITEMS[code].get("name")


def tiers(code):
    return [int(t.text) for t in ITEMS[code].find("warehouseTiers")]


def upgrades(code):
    return [u.text for u in ITEMS[code].find("warehouseUpgrades")]


@pytest.fixture(autouse=True)
def neighbor_levels():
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
    monkeypatch.setattr(event_buildings, "_state_file", lambda: str(tmp_path / "event_buildings.json"))
    monkeypatch.setattr(quest_trees, "_spots_file", lambda: str(tmp_path / "quest_tree_spots.json"))
    monkeypatch.setattr(bot_empires, "STATE_PATH", str(tmp_path / "bot_empires.json"))


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setattr(init_settings, "warehouses", True)


def warehouse(code=AIR, object_id=WH_ID, state="14", **fields):
    """A finished warehouse (state 14 = the builtState of its state machine, "idle")."""
    return dict({"id": object_id, "itemName": name(code), "position": "30,30,0", "referenceItem": None,
                 "state": state}, **fields)


def island_unit(code, object_id=None, **fields):
    return dict({"id": object_id or next(unit_ids), "itemName": name(code), "position": "50,50,0",
                 "referenceItem": None, "state": 0}, **fields)


def make_save(server, objects=(), items=None, cash=100, quests=(), uid=None, experiments=None):
    user_object = copy.deepcopy(INIT_USER)
    player = user_object["userInfo"]["player"]
    player["uid"], player["cash"] = uid or next(UIDS), cash  # the level stays 1: a high one rescales the neighbours
    player["inventory"] = {"items": dict(items or {})}
    user_object["userInfo"]["world"]["objects"].extend(copy.deepcopy(list(objects)))
    user_object["experiments"].update(experiments or {})
    return new_save(server, user_object=user_object, quests=list(quests), fleets={}, battle=None, population=None)


def login(client):
    answers = batch(client, ("UserService.initUser", [{}]))
    assert answers[0]["errorType"] == 0
    return answers[0]["data"]


def perform(step, target, params):
    return ("WorldService.performAction", [step, target, params])


def add(code, warehouse_code=AIR, wh_id=WH_ID, itemid=0, facid=-1, source=None):
    """TWarehouseAdd: [step, the warehouse's save object, [m_params]]."""
    params = {"item": code, "itemid": itemid, "facid": facid}
    if source is not None:
        params["source"] = source
    return perform("add", {"id": wh_id, "position": "30,30,0", "itemName": name(warehouse_code)}, [params])


def place(code, wh_id=WH_ID, position="52,53,2"):
    """TUnitPlaceFromWarehouse: [step, the new unit's save object (id 0 at that moment), [{warehouseIdNum}]]."""
    return perform("placeFromWarehouse", {"id": 0, "position": position, "itemName": name(code)},
                   [{"warehouseIdNum": wh_id}])


def set_state(object_id, code, reference_item):
    """TSetState: [step, the building's save object, [{referenceItem, cancel...}]]."""
    return perform("setState", {"id": object_id, "position": "30,30,0", "itemName": name(code)},
                   [{"referenceItem": reference_item}])


def world(save):
    return save["user_object"]["userInfo"]["world"]


def player_of(save):
    return save["user_object"]["userInfo"]["player"]


def obj(save, object_id):
    return next((o for o in world(save)["objects"] if o["id"] == object_id), None)


def units_on_island(save, code):
    return [o for o in world(save)["objects"] if o["itemName"] == name(code)]


def quest_of(save, quest_name):
    return next((q for q in save["quests"] if q["name"] == quest_name), None)


def quest_state(quest_name, tasks):
    """An open quest with nothing done (the shape of quest_engine.new_quest, which needs a request to build it)."""
    return {"name": quest_name, "complete": False, "expired": False, "progress": [0] * tasks, "completedTasks": 0}


def test_the_flag_is_off_by_default_and_turned_on_by_its_option(monkeypatch):
    assert init_settings.warehouses is False
    monkeypatch.setattr(init_settings, "warehouses", False)  # restored after the test
    monkeypatch.setattr(sys, "argv", ["empires-server.py", "--warehouses"])
    init_settings.read_ops()
    assert init_settings.warehouses is True


def test_the_facts_the_module_relies_on_are_in_the_game_data():
    """The three items, their experiments, tiers and upgrades, the quests that give them."""
    for code, kind, experiment, unit_subtype in ((AIR, "air", "empire_depot_air_master", "air"),
                                                 (NAVY, "navy", "empire_depot_navy_master", "navy"),
                                                 (ARMY, "army", "empire_depot_army_master", "army")):
        item = ITEMS[code]
        assert (item.get("type"), item.get("warehouseType"), item.findtext("components")) == \
            ("building", kind, "WarehouseComponent")
        assert item.find("requiredExperiment").attrib == {"name": experiment, "variants": "3"}
        assert warehouses.EXPERIMENTS[experiment] == 3
        assert item.findtext("requiredLevel") == "23"
        assert item.find("cost").attrib == {"coins": "50000", "wood": "5000", "rare": "50"}
        assert len(tiers(code)) == 11 and len(upgrades(code)) == 10  # one upgrade fewer than tiers
    assert tiers(AIR)[:3] == [2, 8, 16] and tiers(ARMY)[:3] == [4, 8, 16]
    assert set(warehouses.EXPERIMENTS) == {"empire_depot_air_master", "empire_depot_navy_master",
                                           "empire_depot_army_master"}
    for quest_name, reward in (("Q120J", AIR), ("Q120K", NAVY), ("Q120L", ARMY)):
        quest = QUEST[quest_name]
        assert quest.find("requires").attrib == {"type": "level", "count": str(warehouses.GIFT_QUESTS[quest_name])}
        assert quest.find("reward").attrib == {"type": "item", "item": reward, "count": "1"}
    assert [ITEMS[c].get("subtype") for c in (AIR_UNIT, NAVY_UNIT, ARMY_UNIT)] == ["air", "navy", "army"]
    assert ITEMS["Z11"].get("makesDepotStorableItems") == "true"


def test_a_server_without_the_flag_changes_nothing(server, login_clock):
    """Login, a setState with an upgrade and the steps "add" / "placeFromWarehouse" of a warehouse are the old ones:
    the same save goes through the server with warehouses.py doing its work and with the module taken out."""
    runs = []
    for module_works in (True, False):
        with pytest.MonkeyPatch.context() as patch:
            if not module_works:
                patch.setattr(warehouses, "update_warehouses", lambda *args: None)
                patch.setattr(warehouses, "before_set_state", lambda *args: None)
                patch.setattr(warehouses, "handles", lambda *args: False)
            client, sid = make_save(server, objects=[warehouse(items={ARMY_UNIT: 1}), island_unit(AIR_UNIT, 1)],
                                    items={"B241": 9, "B245": 9, "B242": 9, "B246": 9}, uid=885_100_000_001)
            data = login(client)
            answers = batch(client, add(AIR_UNIT, itemid=1), place(ARMY_UNIT), set_state(WH_ID, AIR, "XAD1"))
            runs.append((data, [a["errorType"] for a in answers], stored(server, sid)))
    (data, errors, save), (without_data, without_errors, without_save) = runs

    def stable(user):
        user = copy.deepcopy(user)
        user["userInfo"]["player"].pop("uid"), user.pop("neighbors")
        for world_object in user["userInfo"]["world"]["objects"]:
            world_object.pop("lastUpdated", None)  # the time of the click
        user.pop("leaderboards", None)  # in the answer only: scores by the ids of the player and the neighbours
        return user

    def differences(a, b, path=""):
        if isinstance(a, dict) and isinstance(b, dict):
            return [d for k in sorted(set(a) | set(b), key=str) for d in differences(a.get(k), b.get(k), path + "/" + str(k))]
        if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
            return [d for i, (x, y) in enumerate(zip(a, b)) for d in differences(x, y, path + "/" + str(i))]
        return [] if a == b else [path]

    assert differences(stable(data), stable(without_data)) == []
    assert differences(stable(save["user_object"]), stable(without_save["user_object"])) == []
    assert errors == without_errors
    assert not set(warehouses.EXPERIMENTS) & set(data["experiments"])
    assert "tier" not in obj(save, WH_ID) and obj(save, 1) is not None  # nothing stored, the unit stays


def test_login_gives_the_experiments_and_no_quest_below_level_23(server, on):
    client, sid = make_save(server)

    data = login(client)

    for experiment in warehouses.EXPERIMENTS:
        assert data["experiments"][experiment] == 3
    save = stored(server, sid)
    assert not any(quest_of(save, n) for n in ("Q120J", "Q120K", "Q120L", "QB124", "QB130", "QB134"))
    assert player_of(save)["inventory"]["items"].get(AIR, 0) == 0


def test_the_gift_quests_start_at_their_level_and_give_the_warehouses(server, on, monkeypatch):
    """Q120J / Q120K / Q120L (autoComplete, reward WHS1 / WHN1 / WHA1, sequels QB124 / QB130 / QB134). The level
    check is lowered to 1 here so that the login does not have to be a level 23 one."""
    monkeypatch.setattr(warehouses, "GIFT_QUESTS", {"Q120J": 1, "Q120K": 1, "Q120L": 1})
    client, sid = make_save(server)

    login(client)

    save = stored(server, sid)
    items = player_of(save)["inventory"]["items"]
    assert (items[AIR], items[NAVY], items[ARMY]) == (1, 1, 1)
    for gift, sequel in (("Q120J", "QB124"), ("Q120K", "QB130"), ("Q120L", "QB134")):
        assert quest_of(save, gift)["complete"] is True
        assert quest_of(save, sequel) is not None
        assert [s.get("name") for s in QUEST[gift].find("sequels")] == [sequel]


def test_an_island_unit_put_in_the_warehouse_leaves_the_island_and_stays_in_the_warehouse(server, on):
    """TWarehouseAdd with the unit's object id; the client has removed the unit from the map without telling."""
    client, sid = make_save(server, objects=[warehouse(), island_unit(AIR_UNIT, 777001)])

    answers = batch(client, add(AIR_UNIT, itemid=777001))

    assert answers[0]["errorType"] == 0 and answers[0]["data"] == {"id": WH_ID}
    save = stored(server, sid)
    assert obj(save, 777001) is None and units_on_island(save, AIR_UNIT) == []
    held = obj(save, WH_ID)
    assert held["items"] == {AIR_UNIT: 1} and held["tier"] == 1 and held["limit"] == tiers(AIR)[0]


def test_the_warehouse_contents_come_back_with_the_island_at_the_next_login(server, on):
    """WarehouseComponent.<init> reads items / tier from the world object: they have to survive F5, and the unit that
    went in must not be on the island again (no duplicate)."""
    client, sid = make_save(server, objects=[warehouse(), island_unit(AIR_UNIT, 777001), island_unit(AIR_UNIT, 777002)])
    batch(client, add(AIR_UNIT, itemid=777001), add(AIR_UNIT, itemid=777002))

    data = login(client)

    objects = data["userInfo"]["world"]["objects"]
    (held,) = [o for o in objects if o["id"] == WH_ID]
    assert held["items"] == {AIR_UNIT: 2} and held["tier"] == 1
    # Fleet.<init> would hold a warehouse unit again from store[i] == 2; the login carries no fleet to do that
    assert data["userInfo"]["world"]["fleets"] == []
    assert not [o for o in objects if o["itemName"] == name(AIR_UNIT)]


def test_taking_a_unit_out_puts_it_on_the_island_with_the_next_object_id(server, on):
    """TUnitPlaceFromWarehouse: the new unit's save object has id 0; the server gives it ++globalObjectId (the
    client's IslandWorld.getUniqueID does the same) and the warehouse loses one."""
    client, sid = make_save(server, objects=[warehouse(items={AIR_UNIT: 2}, tier=1)])
    next_id = world(stored(server, sid))["globalObjectId"] + 1

    answers = batch(client, place(AIR_UNIT, position="52,53,2"))

    assert answers[0]["errorType"] == 0 and answers[0]["data"] == {"id": next_id}
    save = stored(server, sid)
    (unit,) = units_on_island(save, AIR_UNIT)
    assert (unit["id"], unit["position"], unit["itemName"]) == (next_id, "52,53,2", name(AIR_UNIT))
    assert world(save)["globalObjectId"] == next_id
    assert obj(save, WH_ID)["items"] == {AIR_UNIT: 1}


def test_a_round_trip_loses_and_duplicates_nothing(server, on):
    client, sid = make_save(server, objects=[warehouse(), island_unit(AIR_UNIT, 777001)])
    batch(client, add(AIR_UNIT, itemid=777001))
    batch(client, place(AIR_UNIT, position="60,61,0"))
    data = login(client)

    objects = data["userInfo"]["world"]["objects"]
    assert len([o for o in objects if o["itemName"] == name(AIR_UNIT)]) == 1
    (held,) = [o for o in objects if o["id"] == WH_ID]
    assert held["items"] == {}
    assert AIR_UNIT not in player_of(stored(server, sid))["inventory"]["items"]  # not turned into a stock unit


def test_the_last_unit_takes_its_key_with_it(server, on):
    client, sid = make_save(server, objects=[warehouse(items={AIR_UNIT: 1})])

    batch(client, place(AIR_UNIT))

    assert obj(stored(server, sid), WH_ID)["items"] == {}


def test_requests_the_client_cannot_make_change_nothing(server, on):
    """A unit of another type, a unit that is in a market, an unknown unit, a unit that is gone, an empty warehouse,
    a warehouse that is not finished, an object that is not a warehouse."""
    objects = [warehouse(), warehouse(object_id=WH2_ID, state="5"), island_unit(ARMY_UNIT, 777001),
               island_unit(AIR_UNIT, 777002, data={"unit": 2}), island_unit(AIR_UNIT, 777003)]
    client, sid = make_save(server, objects=objects)
    before = stored(server, sid)

    answers = batch(client, add(ARMY_UNIT, itemid=777001),  # an army unit into the air depot
                    add(AIR_UNIT, itemid=777002),  # in a market (WorldUnitManager.UNIT_IN_MARKET)
                    add(AIR_UNIT, itemid=777999),  # gone
                    add("NOPE", itemid=777001),
                    add(AIR_UNIT, wh_id=WH2_ID, itemid=777003),  # not built (state 5 < builtState 14)
                    add(AIR_UNIT, wh_id=777002, itemid=777002),  # the target is a unit
                    place(AIR_UNIT), place(ARMY_UNIT))  # nothing stored

    assert [a["errorType"] for a in answers] == [0] * 8
    after = stored(server, sid)
    assert world(after)["objects"] == world(before)["objects"]
    assert world(after)["globalObjectId"] == world(before)["globalObjectId"]


def test_the_capacity_of_the_tier_is_the_limit(server, on):
    """getCapacityAtTier: tier 1 of the air depot takes 2 units (XML), the third is refused."""
    assert tiers(AIR)[0] == 2
    units = [island_unit(AIR_UNIT, 777000 + i) for i in range(1, 4)]
    client, sid = make_save(server, objects=[warehouse()] + units)

    batch(client, *[add(AIR_UNIT, itemid=777000 + i) for i in range(1, 4)])

    save = stored(server, sid)
    assert obj(save, WH_ID)["items"] == {AIR_UNIT: 2}
    assert len(units_on_island(save, AIR_UNIT)) == 1  # the third one stays where it was


def test_each_warehouse_takes_its_own_kind_of_unit(server, on):
    objects = [warehouse(NAVY, WH_ID), warehouse(ARMY, WH2_ID), island_unit(NAVY_UNIT, 777001),
               island_unit(ARMY_UNIT, 777002), island_unit(AIR_UNIT, 777003)]
    client, sid = make_save(server, objects=objects)

    batch(client, add(NAVY_UNIT, NAVY, WH_ID, 777001), add(ARMY_UNIT, ARMY, WH2_ID, 777002),
          add(AIR_UNIT, NAVY, WH_ID, 777003))

    save = stored(server, sid)
    assert obj(save, WH_ID)["items"] == {NAVY_UNIT: 1} and obj(save, WH2_ID)["items"] == {ARMY_UNIT: 1}
    assert obj(save, 777003) is not None
    assert obj(save, WH2_ID)["limit"] == tiers(ARMY)[0] == 4


def test_a_unit_from_the_inventory_takes_one_from_it(server, on):
    """SOURCE_INVENTORY: GMObjectPlace.placeItem = Player.removeInventoryItem; the unit has no id (itemid 0)."""
    client, sid = make_save(server, objects=[warehouse()], items={AIR_UNIT: 1})

    batch(client, add(AIR_UNIT, source=SOURCE_INVENTORY), add(AIR_UNIT, source=SOURCE_INVENTORY))

    save = stored(server, sid)
    assert obj(save, WH_ID)["items"] == {AIR_UNIT: 1}  # the second had nothing to take it from
    assert AIR_UNIT not in player_of(save)["inventory"]["items"]
    assert units_on_island(save, AIR_UNIT) == []


def test_a_unit_bought_in_the_store_costs_what_placing_it_costs(server, on):
    """SOURCE_STORE: Player.buyItem(item, cash != 0) -> the item's cash; the "place" step charges a unit its cash."""
    price = int(ITEMS[AIR_UNIT].find("cost").get("cash"))
    assert price == 16
    client, sid = make_save(server, objects=[warehouse()], cash=100)

    batch(client, add(AIR_UNIT, source=SOURCE_STORE))

    save = stored(server, sid)
    assert player_of(save)["cash"] == 100 - price
    assert obj(save, WH_ID)["items"] == {AIR_UNIT: 1}


def test_a_unit_collected_from_a_barracks_does_the_collect_click(server, on):
    """Z11 Barracks 01 (makesDepotStorableItems): state 10 harvestable, clickNext 11 harvesting, autoNext 8 idle
    (DefaultContractStateMachine). The client sends no setState (shouldSendSetStateTransaction false), the server
    makes the same transition as for a plain setState and gives the same experience."""
    barracks = {"id": BARRACKS_ID, "itemName": name("Z11"), "position": "20,20,0", "referenceItem": ARMY_UNIT,
                "state": "10", "lastUpdated": 0}
    client, sid = make_save(server, objects=[warehouse(ARMY, WH_ID), barracks])
    plain, plain_sid = make_save(server, objects=[warehouse(ARMY, WH_ID), copy.deepcopy(barracks)])
    batch(plain, perform("setState", {"id": BARRACKS_ID, "position": "20,20,0", "itemName": name("Z11")},
                         [{"referenceItem": None}]))

    batch(client, add(ARMY_UNIT, ARMY, WH_ID, facid=BARRACKS_ID, source=SOURCE_BUILDING))

    save, expected = stored(server, sid), stored(server, plain_sid)
    assert obj(save, BARRACKS_ID)["state"] == obj(expected, BARRACKS_ID)["state"] == "8"
    assert obj(save, BARRACKS_ID)["referenceItem"] is None
    assert player_of(save)["xp"] == player_of(expected)["xp"]
    assert obj(save, WH_ID)["items"] == {ARMY_UNIT: 1}
    assert len(units_on_island(save, ARMY_UNIT)) == len(units_on_island(stored(server, plain_sid), ARMY_UNIT))
    assert len(units_on_island(save, ARMY_UNIT)) == 1  # the one that INIT_USER has; none was made


def test_a_building_that_is_not_a_unit_maker_gives_no_unit(server, on):
    farm = {"id": BARRACKS_ID, "itemName": name("R00"), "position": "20,20,0", "referenceItem": None, "state": "0"}
    client, sid = make_save(server, objects=[warehouse(ARMY, WH_ID), farm])

    batch(client, add(ARMY_UNIT, ARMY, WH_ID, facid=BARRACKS_ID, source=SOURCE_BUILDING),
          add(ARMY_UNIT, ARMY, WH_ID, facid=999, source=SOURCE_BUILDING))

    assert obj(stored(server, sid), WH_ID).get("items", {}) == {}


@pytest.mark.parametrize("reference_item", [None, AIR_UNIT])  # idle, or making another unit
def test_a_barracks_gives_only_the_unit_it_has_made(server, on, reference_item):
    """WarehouseHoverManager.objectValidForStorage: the drop is the unit the building has ready (its referenceItem).
    An idle barracks or one with another unit gives none, and its state stays."""
    barracks = {"id": BARRACKS_ID, "itemName": name("Z11"), "position": "20,20,0", "referenceItem": reference_item,
                "state": "10", "lastUpdated": 0}
    client, sid = make_save(server, objects=[warehouse(ARMY, WH_ID), barracks])

    batch(client, add(ARMY_UNIT, ARMY, WH_ID, facid=BARRACKS_ID, source=SOURCE_BUILDING))

    save = stored(server, sid)
    assert obj(save, WH_ID).get("items", {}) == {}
    assert (obj(save, BARRACKS_ID)["state"], obj(save, BARRACKS_ID)["referenceItem"]) == ("10", reference_item)


def test_the_le_factory_without_the_parts_gives_no_unit(server, on):
    """LEUnitPartsGather.canFinish: a factory unit needs all its parts; with none in the inventory there is no unit."""
    assert ITEMS["LEF1"].get("name")
    factory = {"id": BARRACKS_ID, "itemName": name("LEF1"), "position": "20,20,0", "referenceItem": None, "state": "0"}
    client, sid = make_save(server, objects=[warehouse(ARMY, WH_ID), factory])

    batch(client, add(ARMY_UNIT, ARMY, WH_ID, facid=BARRACKS_ID, source=SOURCE_BUILDING))

    assert obj(stored(server, sid), WH_ID).get("items", {}) == {}


def test_a_unit_moved_from_one_warehouse_to_another(server, on):
    """GMWarehouseObjectPlace sets the hover source to the warehouse it takes the unit from (facid), removeFromSource
    = WarehouseComponent.remove; the drop adds it to the other one."""
    objects = [warehouse(object_id=WH_ID, items={AIR_UNIT: 1}), warehouse(object_id=WH2_ID)]
    client, sid = make_save(server, objects=objects)

    batch(client, add(AIR_UNIT, wh_id=WH2_ID, facid=WH_ID), add(AIR_UNIT, wh_id=WH2_ID, facid=WH_ID))

    save = stored(server, sid)
    assert obj(save, WH_ID)["items"] == {} and obj(save, WH2_ID)["items"] == {AIR_UNIT: 1}


@pytest.mark.parametrize("count", [1, 2])
def test_dropping_a_unit_back_into_its_own_warehouse_changes_nothing(server, on, count):
    """Out of the warehouse and back in (facid = its own id), full (count 2 of 2) or not."""
    client, sid = make_save(server, objects=[warehouse(items={AIR_UNIT: count})])

    batch(client, add(AIR_UNIT, facid=WH_ID))

    assert obj(stored(server, sid), WH_ID)["items"] == {AIR_UNIT: count}


def test_the_markets_add_is_still_the_markets(server, on):
    """"add" is also TMarketAdd: {item: resource index, units, type: 'resource'} on a Market. With the flag on the
    market still takes its resources."""
    market = {"id": MARKET_ID, "itemName": name("R00"), "position": "40,40,0", "referenceItem": None, "state": 0}
    client, sid = make_save(server, objects=[warehouse(), market])
    before = world(stored(server, sid))["resources"]["aluminum"]

    answers = batch(client, perform("add", {"id": MARKET_ID, "position": "40,40,0", "itemName": "Market"},
                                    [{"item": 3, "units": 200, "type": "resource"}]))

    assert answers[0]["errorType"] == 0
    save = stored(server, sid)
    assert world(save)["resources"]["aluminum"] == before - 200  # resource index 3 = aluminum
    assert obj(save, MARKET_ID)["type"] == "resource" and "items" not in obj(save, WH_ID)


def test_the_upgrade_raises_the_tier_and_takes_the_parts(server, on):
    """XAD1 = warehouseUpgradesAsArray[0]: 4 parts, countv1 each; the setState carries the item's code."""
    upgrade = ITEMS[upgrades(AIR)[0]]
    parts = {p.get("code"): int(p.get("countv1")) for p in upgrade.findall("part")}
    assert len(parts) == 4 and set(parts.values()) == {3}
    inventory = {code: 5 for code in parts}
    client, sid = make_save(server, objects=[warehouse()], items=inventory)

    answers = batch(client, set_state(WH_ID, AIR, "XAD1"))

    assert answers[0]["errorType"] == 0
    save = stored(server, sid)
    assert obj(save, WH_ID)["tier"] == 2 and obj(save, WH_ID)["limit"] == tiers(AIR)[1] == 8
    assert player_of(save)["inventory"]["items"] == {code: 5 - n for code, n in parts.items()}
    assert str(obj(save, WH_ID)["state"]) == "14"  # state 15 "upgrading" goes back to idle at once


def test_a_bigger_warehouse_takes_more_units(server, on):
    client, sid = make_save(server, objects=[warehouse(tier=2, items={AIR_UNIT: 2}), island_unit(AIR_UNIT, 777001)])

    batch(client, add(AIR_UNIT, itemid=777001))

    assert obj(stored(server, sid), WH_ID)["items"] == {AIR_UNIT: 3}


@pytest.mark.parametrize("tier", [2, 6, 10])
def test_each_tier_asks_for_its_own_upgrade_item(server, on, tier):
    """warehouseUpgradesAsArray[tier - 1]: XAD1, XAD2 x4, XAD3 x4, XAD4. A wrong item changes no tier."""
    expected = upgrades(AIR)[tier - 1]
    wrong = upgrades(AIR)[0] if expected != upgrades(AIR)[0] else "XAD2"
    inventory = {p.get("code"): 20 for code in ("XAD1", "XAD2", "XAD3", "XAD4") for p in ITEMS[code].findall("part")}
    client, sid = make_save(server, objects=[warehouse(tier=tier)], items=inventory)

    batch(client, set_state(WH_ID, AIR, wrong))
    assert obj(stored(server, sid), WH_ID)["tier"] == tier
    assert player_of(stored(server, sid))["inventory"]["items"] == inventory

    batch(client, set_state(WH_ID, AIR, expected))
    save = stored(server, sid)
    assert obj(save, WH_ID)["tier"] == tier + 1 and obj(save, WH_ID)["limit"] == tiers(AIR)[tier]
    taken = {p.get("code"): int(p.get("countv1")) for p in ITEMS[expected].findall("part")}
    assert player_of(save)["inventory"]["items"] == {code: n - taken.get(code, 0) for code, n in inventory.items()}


def test_the_last_tier_cannot_be_upgraded(server, on):
    inventory = {p.get("code"): 99 for p in ITEMS["XAD4"].findall("part")}
    client, sid = make_save(server, objects=[warehouse(tier=11)], items=inventory)

    batch(client, set_state(WH_ID, AIR, "XAD4"))

    assert obj(stored(server, sid), WH_ID)["tier"] == 11
    assert player_of(stored(server, sid))["inventory"]["items"] == inventory


def test_the_army_and_navy_depots_use_their_own_upgrades(server, on):
    client, sid = make_save(server, objects=[warehouse(ARMY, WH_ID), warehouse(NAVY, WH2_ID)],
                            items={p.get("code"): 9 for code in ("XMD1", "XND1") for p in ITEMS[code].findall("part")})

    batch(client, set_state(WH_ID, ARMY, "XMD1"), set_state(WH2_ID, NAVY, "XND1"))

    save = stored(server, sid)
    assert (obj(save, WH_ID)["tier"], obj(save, WH_ID)["limit"]) == (2, tiers(ARMY)[1])
    assert (obj(save, WH2_ID)["tier"], obj(save, WH2_ID)["limit"]) == (2, tiers(NAVY)[1])


def test_a_unit_in_the_depot_counts_for_the_depot_quest(server, on):
    """QB124 task 3 countUnitsPlacedInDepot (WHS1, total 1; the meaning is read from the name, not verified in the
    client): one stored unit completes the task."""
    task = QUEST["QB124"].findall("tasks/task")[2]
    assert (task.get("action"), task.get("item"), task.get("total")) == ("countUnitsPlacedInDepot", AIR, "1")
    client, sid = make_save(server, objects=[warehouse(), island_unit(AIR_UNIT, 777001)],
                            quests=[quest_state("QB124", 3)])

    answers = batch(client, add(AIR_UNIT, itemid=777001))

    quest = quest_of(stored(server, sid), "QB124")
    assert quest["progress"][2] == 1 and quest["completedTasks"] & 4
    assert any(q["name"] == "QB124" for q in answers[0]["metadata"]["QuestComponent"])


def test_an_upgrade_finishes_the_upgrade_quest(server, on):
    """QB126: countDepotsUpgraded (WHS1, warehouseMinTier 2, total 1), rewards B245 and B241 once each."""
    task = QUEST["QB126"].find("tasks/task")
    assert (task.get("action"), task.get("item"), task.get("warehouseMinTier")) == ("countDepotsUpgraded", AIR, "2")
    assert sorted(r.get("item") for r in QUEST["QB126"].findall("reward")) == ["B241", "B245"]
    parts = {p.get("code"): 5 for p in ITEMS["XAD1"].findall("part")}
    client, sid = make_save(server, objects=[warehouse()], items=parts, quests=[quest_state("QB126", 1)])

    batch(client, set_state(WH_ID, AIR, "XAD1"))

    save = stored(server, sid)
    assert quest_of(save, "QB126")["complete"] is True
    items = player_of(save)["inventory"]["items"]
    assert items["B241"] == 5 - 3 + 1 and items["B245"] == 5 - 3 + 1


def test_units_of_a_warehouse_are_not_taken_while_a_unit_of_the_island_with_that_code_is_held(server, on):
    """A unit that a fleet or market holds (data.unit != 0) is not stored (objectValidForStorage): of two island
    units with the code only the free one goes."""
    client, sid = make_save(server, objects=[warehouse(), island_unit(AIR_UNIT, 777001, data={"unit": 1}),
                                             island_unit(AIR_UNIT, 777002)])

    batch(client, add(AIR_UNIT, itemid=777001), add(AIR_UNIT, itemid=777002))

    save = stored(server, sid)
    assert obj(save, 777001) is not None and obj(save, 777002) is None
    assert obj(save, WH_ID)["items"] == {AIR_UNIT: 1}
