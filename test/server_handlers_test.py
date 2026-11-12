"""The game calls that spend or grant cash, resources and items, end to end: AMF batches through the server's real
gateway and save game layer (flask-session with SQLAlchemy and msgspec, save.db in a temporary folder), each save
read back from the database after the call (`server`: the app as configure_app sets it up, conftest.py).

The expected values come from the client (assets/ZGame.109338.swf, read with turkce/araclar/abc.py: what the client
changes locally before it sends the call, the server must store the same, or the next load shows other numbers) and
from assets/29oct2012/gameSettings_with_fixes.xml, read here with ElementTree, not with the server's lookups."""
import copy
import itertools
import json
import math
import os
import time
import xml.etree.ElementTree as ET

import libscrc
import pytest

import logger
from session_layer_test import INIT_USER, batch, new_save, stored

empires_server = __import__('empires-server')

HERE = os.path.dirname(__file__)
XML = ET.parse(os.path.join(HERE, "..", "assets", "29oct2012", "gameSettings_with_fixes.xml")).getroot()
ITEMS = {item.get("code"): item for item in XML.find("items").findall("item")}
CALL_FAILED = empires_server.CALL_FAILED


@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    monkeypatch.setattr(logger.socketio, "emit", lambda *args, **kwargs: None)  # no log page in tests
    monkeypatch.setattr(empires_server.settings, "crash_log", False)


UIDS = itertools.count(700_000_000_001)  # not the uid of a bot (bot_empires.FIRST_UID 900_000_000_001 and up)


def player_save(app, edit=lambda user_object: None):
    """A client with a new player's save game (test/init_user.json) of its own uid, changed by edit(user_object) before
    it is saved, its save id and the uid. lastEnergyCheck is now: handle_quest_progress replenishes energy every
    300 s since then, not during a test."""
    user_object = copy.deepcopy(INIT_USER)
    uid = next(UIDS)
    user_object["userInfo"]["player"]["uid"] = uid
    user_object["userInfo"]["player"]["lastEnergyCheck"] = time.time()
    edit(user_object)
    client, sid = new_save(app, user_object=user_object, quests=[], fleets={}, battle=None, population=None)
    return client, sid, uid


def world_objects(user_object):
    return user_object["userInfo"]["world"]["objects"]


def inventory(user_object):
    return user_object["userInfo"]["player"]["inventory"]["items"]


def player(save):
    return save["user_object"]["userInfo"]["player"]


def resources(save):
    return save["user_object"]["userInfo"]["world"]["resources"]


def zid(sid):
    """The visitor's id the server uses in other saves (game_settings.get_zid): ISO CRC-64 of the save id // 2048."""
    return libscrc.iso(sid.encode()) // 2048


def xml_cash(code):
    return int(ITEMS[code].find("cost").get("cash"))


def xml_resource_types():
    """<resources><resource index type>: the market sends the index (WorldResourceManager.getResourceTypeFromIndex)."""
    return {int(e.get("index")): e.get("type") for e in XML.find("resources").findall("resource")}


def a_plain_cash_item():
    """A consumable bought with cash into the inventory: no limited edition (requiredDate, GameItem.getModifiedCash
    gives limited editions a discount), no resource and not an expansion key (buy_item treats those apart)."""
    return next(item for item in ITEMS.values()
                if item.get("type") == "consumable" and item.get("buyable") == "true"
                and item.find("cost") is not None and int(item.find("cost").get("cash", "0")) > 0
                and item.find("requiredDate") is None and item.get("subtype") not in ("expansion", "energy", "refill")
                and item.get("resourceType") is None)


# UserService.buyItem


def test_buying_an_item_with_cash_puts_it_in_the_inventory(server):
    """Player.buyGameItem / UI.buyAndAddToInventory: Player.buyItem with useCash takes item.cash * amount (item.cash =
    GameItem.getModifiedCash(1) = ceil(xmlCash) without price tests) and addToInventory(code, amount) adds amount;
    TBuyItem.data sends code, useCash and amount. Nothing else is paid with cash."""
    item = a_plain_cash_item()
    code = item.get("code")
    client, sid, _ = player_save(server)
    before = stored(server, sid)

    answers = batch(client, ("UserService.buyItem", [{"code": code, "useCash": True, "amount": 3}]))

    assert answers[0]["errorType"] == 0
    after = stored(server, sid)
    assert player(after)["cash"] == player(before)["cash"] - 3 * xml_cash(code)
    assert player(after)["inventory"]["items"] == dict(player(before)["inventory"]["items"], **{code: 3})
    assert resources(after) == resources(before)


def test_buying_more_of_an_item_adds_to_what_the_inventory_has(server):
    item = a_plain_cash_item()
    code = item.get("code")
    client, sid, _ = player_save(server, lambda user_object: inventory(user_object).update({code: 4}))

    batch(client, ("UserService.buyItem", [{"code": code, "useCash": True, "amount": 2}]))

    assert player(stored(server, sid))["inventory"]["items"][code] == 4 + 2  # Player.addToInventory adds


def test_buying_resources_with_cash_adds_their_yield(server):
    """UI.onMarketClick, resource: Player.buyItem(item, useCash) takes item.cash, then
    resources.updateResourceAmount(resourceType, resourceYield), and sends TBuyItem(code, useCash, 1).
    RS07 in the XML: resource07, resourceType oil, cost cash 5, resourceYield 50."""
    item = ITEMS["RS07"]
    resource_type, resource_yield = item.get("resourceType"), int(item.find("resourceYield").text)
    client, sid, _ = player_save(server)
    before = stored(server, sid)

    answers = batch(client, ("UserService.buyItem", [{"code": "RS07", "useCash": True, "amount": 1}]))

    assert answers[0]["errorType"] == 0
    after = stored(server, sid)
    assert player(after)["cash"] == player(before)["cash"] - xml_cash("RS07")
    assert resources(after) == dict(resources(before), **{resource_type: resources(before)[resource_type]
                                                          + resource_yield})
    assert player(after)["inventory"] == player(before)["inventory"]  # a resource is not an inventory item


def test_buying_rare_resources_with_coins(server):
    """Player.buyItem without cash: xp += GameSettingsInit.getBuyXp(coins) = max(floor(coins * buyXpGainRatio),
    buyXpGainMin) = 0 (both 0 in the XML), then each resourceCost: updateResourceAmount(type, -amount * n).
    UI.onMarketClick then adds resourceYield. RS11 in the XML: resource01a, aluminum, cost coins 4000, yield 10."""
    item = ITEMS["RS11"]
    coins = int(item.find("cost").get("coins"))
    resource_type, resource_yield = item.get("resourceType"), int(item.find("resourceYield").text)
    assert XML.find("gamesettings").get("buyXpGainRatio") == "0" and XML.find("gamesettings").get("buyXpGainMin") == "0"
    client, sid, _ = player_save(server)
    before = stored(server, sid)  # init_user.json: 5000 coins, enough for one

    answers = batch(client, ("UserService.buyItem", [{"code": "RS11", "useCash": False, "amount": 1}]))

    assert answers[0]["errorType"] == 0
    after = stored(server, sid)
    assert resources(after) == dict(resources(before), coins=resources(before)["coins"] - coins,
                                    **{resource_type: resources(before)[resource_type] + resource_yield})
    assert (player(after)["cash"], player(after)["xp"]) == (player(before)["cash"], player(before)["xp"])


def test_buying_an_unknown_item_changes_nothing(server):
    """There is no item with this code in the XML: the call fails, its changes are undone (guarded_call)."""
    assert "NOSUCH" not in ITEMS
    client, sid, _ = player_save(server)
    before = stored(server, sid)

    answers = batch(client, ("UserService.buyItem", [{"code": "NOSUCH", "useCash": True, "amount": 1}]))

    assert answers[0]["errorType"] == CALL_FAILED
    assert stored(server, sid) == before


# UserService.buyExpansion


def test_buying_an_expansion_sets_its_bit(server):
    """GMExpansion.buyExpansion: player.expansions.setBit(m_lastValidIndex), TBuyExpansion sends that index.
    BitArray.setBit: m_data[index >> 5] |= 1 << (index - (index >> 5 << 5)) (SHIFTS_PER_INDEX 5).
    Index 37: word 1, bit 5; init_user.json's word 1 is 0 and 37 is not a starting expansion (90,91,104,...)."""
    assert "37" not in XML.find("gamesettings").get("startingExpansionIndexes").split(",")
    client, sid, _ = player_save(server)
    before = stored(server, sid)
    data = list(player(before)["expansions"]["data"])
    assert data[1] == 0

    answers = batch(client, ("UserService.buyExpansion", [{"code": "x01", "useCash": False, "amount": 1, "index": 37,
                                                           "skipInventory": 1}]))

    assert answers[0]["errorType"] == 0
    data[1] |= 1 << 5
    assert player(stored(server, sid))["expansions"]["data"] == data


def test_an_expansion_bought_twice_stays_set(server):
    """setBit ors the bit in: the other bits of the word stay. Word 4 of init_user.json is 805306368 (bits 28, 29:
    the starting expansions 156, 157 would be there), index 4*32 + 3 = 131 adds bit 3."""
    client, sid, _ = player_save(server)
    data = list(player(stored(server, sid))["expansions"]["data"])
    call = ("UserService.buyExpansion", [{"code": "x01", "useCash": False, "amount": 1, "index": 131,
                                          "skipInventory": 1}])

    batch(client, call)
    batch(client, call)

    data[4] |= 1 << 3
    assert player(stored(server, sid))["expansions"]["data"] == data


# WorldService.performAction on a Market: add / list / remove (TMarketAdd, TMarketList, TMarketRemove)


MARKET_ID = 990001


def market_save(server):
    """A save with a Market (XML R00, className Market) in its world."""
    client, sid, _ = player_save(server, lambda user_object: world_objects(user_object).append(
        {"id": MARKET_ID, "itemName": ITEMS["R00"].get("name"), "position": "40,40,0", "referenceItem": None,
         "state": 0}))
    return client, sid


def market_action(step, params):
    """TWorldState.signedWorldAction(step, m_params): [step, the object, [m_params]]."""
    return ("WorldService.performAction", [step, {"id": MARKET_ID, "position": "40,40,0", "itemName": "Market"},
                                           [params]])


def stored_market(save):
    return next(e for e in save["user_object"]["userInfo"]["world"]["objects"] if e["id"] == MARKET_ID)


def test_putting_resources_on_the_market_takes_them(server):
    """MarketHost.onAdd takes the units from its copy of the resources (m_worldResourceAmounts[type of the index] -=
    RESOURCE_INCREMENT, again for each increment), MarketHost.onSuccess makes that copy the player's resources.
    TMarketAdd sends {item: index, units, type: 'resource'} (TYPE_RESOURCE = 'resource')."""
    index, units = 3, 200
    resource_type = xml_resource_types()[index]
    client, sid = market_save(server)
    before = stored(server, sid)
    assert resources(before)[resource_type] >= units  # init_user.json: 1000 aluminum

    answers = batch(client, market_action("add", {"item": index, "units": units, "type": "resource"}),
                    market_action("list", {}))

    assert [a["errorType"] for a in answers] == [0, 0]
    after = stored(server, sid)
    assert resources(after) == dict(resources(before), **{resource_type: resources(before)[resource_type] - units})
    order = {"type": "resource", "item": index, "units": units}
    assert {k: stored_market(after)[k] for k in order} == order
    assert {k: answers[1]["data"][0][k] for k in order} == order  # TMarketList: what the market sells


def test_taking_resources_off_the_market_gives_them_back(server):
    """MarketHost.onRemove gives the units back to its copy of the resources (+= units); TMarketRemove sends
    {units, item}; the answer is ['success'] (TMarketRemove.onComplete: data[0] == 'success' else onFail)."""
    index, units = 1, 20
    resource_type = xml_resource_types()[index]
    client, sid = market_save(server)
    before = stored(server, sid)

    batch(client, market_action("add", {"item": index, "units": units, "type": "resource"}))
    answers = batch(client, market_action("remove", {"item": index, "units": units}))

    assert answers[0]["data"] == ["success"]
    after = stored(server, sid)
    assert resources(after) == resources(before)
    assert {k: stored_market(after)[k] for k in ("type", "item", "units")} == dict.fromkeys(("type", "item", "units"))


INFANTRY = ITEMS["U01"]  # a unit: Buildable


def unit_market_save(server, island=2, inventory_units=5, held=0):
    """A Market and `island` infantry units on the island (`held` of them already in a market: data.unit 2)."""
    def edit(user_object):
        user_object["userInfo"]["world"]["objects"] = [e for e in world_objects(user_object)
                                                       if e.get("itemName") != INFANTRY.get("name")]
        world_objects(user_object).append({"id": MARKET_ID, "itemName": ITEMS["R00"].get("name"),
                                           "position": "40,40,0", "referenceItem": None, "state": 0})
        for i in range(island):
            world_objects(user_object).append({"id": 980100 + i, "itemName": INFANTRY.get("name"),
                                               "position": "%d,50,0" % (30 + i), "referenceItem": None, "state": 0,
                                               **({"data": {"unit": 2}} if i < held else {})})
        inventory(user_object)[INFANTRY.get("code")] = inventory_units
    client, sid, _ = player_save(server, edit)
    return client, sid


def held_on_island(save):
    return sorted(e["id"] for e in world_objects(save["user_object"])
                  if e.get("itemName") == INFANTRY.get("name") and (e.get("data") or {}).get("unit") == 2)


def test_units_for_the_market_come_from_the_island_first(server):
    """MarketHost.removeInventoryItem: first the island's free units of the code (m_availableWorldUnits ->
    m_unavailableWorldUnits; onSuccess: WorldUnitManager.holdUnit(code, UNIT_IN_MARKET 2)), the rest from the
    inventory copy (only if it has that many), which onSuccess makes the player's inventory. After a reload the
    client holds a unit from its saved data.unit (WorldUnitComponent.<init>), so that is what the server keeps."""
    client, sid = unit_market_save(server)
    code = INFANTRY.get("code")

    answers = batch(client, market_action("add", {"item": code, "units": 4, "type": "buildable"}),
                    market_action("list", {}))

    assert [a["errorType"] for a in answers] == [0, 0]
    after = stored(server, sid)
    assert held_on_island(after) == [980100, 980101]
    assert inventory(after["user_object"])[code] == 5 - 2
    order = {"type": "buildable", "item": code, "units": 4}
    assert {k: answers[1]["data"][0][k] for k in order} == order


def test_units_taken_off_the_market_go_back_to_the_island_first(server):
    """MarketHost.returnInventoryItem: back to the held island units first (releaseUnit), the rest to the inventory;
    TMarketRemove answers ['success']."""
    client, sid = unit_market_save(server)
    code = INFANTRY.get("code")
    before = stored(server, sid)

    batch(client, market_action("add", {"item": code, "units": 4, "type": "buildable"}))
    answers = batch(client, market_action("remove", {"item": code, "units": 4}))

    assert answers[0]["data"] == ["success"]
    after = stored(server, sid)
    assert held_on_island(after) == []
    assert inventory(after["user_object"])[code] == 5
    def units(save):
        return [e for e in world_objects(save["user_object"]) if e.get("itemName") == INFANTRY.get("name")]
    assert units(after) == units(before)  # as they were, no data left behind


def test_a_bigger_order_sends_the_new_total(server):
    """Market.onList copies the order into m_proposedSale; onAdd increments it: an add sends the new total, so the
    old order is given back before the new one is taken."""
    client, sid = unit_market_save(server)
    code = INFANTRY.get("code")

    batch(client, market_action("add", {"item": code, "units": 1, "type": "buildable"}),
          market_action("add", {"item": code, "units": 3, "type": "buildable"}))

    after = stored(server, sid)
    assert held_on_island(after) == [980100, 980101]
    assert inventory(after["user_object"])[code] == 5 - 1


def test_too_few_units_in_the_inventory_are_not_taken(server):
    """MarketHost.removeInventoryItem subtracts the rest only when m_playerInventory[item] >= it."""
    client, sid = unit_market_save(server, island=0, inventory_units=1)
    code = INFANTRY.get("code")

    batch(client, market_action("add", {"item": code, "units": 2, "type": "buildable"}))

    assert inventory(stored(server, sid)["user_object"])[code] == 1


def test_an_order_that_took_too_few_gives_back_only_what_it_took(server):
    """The client offers no more than numAvailableItems; an order the server could not fill (nothing taken here)
    gives nothing back, so no units are made from nothing."""
    client, sid = unit_market_save(server, island=0, inventory_units=1)
    code = INFANTRY.get("code")

    batch(client, market_action("add", {"item": code, "units": 2, "type": "buildable"}),
          market_action("remove", {"item": code, "units": 2}))

    assert inventory(stored(server, sid)["user_object"])[code] == 1


def test_an_order_saved_before_units_were_taken_gives_none_back(server):
    """Before this, the server stored a buildable order without taking its units ("Can't reserve"): taking such an
    order off must not add them to the inventory."""
    code = INFANTRY.get("code")
    client, sid, _ = player_save(server, lambda user_object: (
        world_objects(user_object).append({"id": MARKET_ID, "itemName": ITEMS["R00"].get("name"),
                                           "position": "40,40,0", "referenceItem": None, "state": 0,
                                           "type": "buildable", "item": code, "units": 3}),
        inventory(user_object).__setitem__(code, 5)))

    answers = batch(client, market_action("remove", {"item": code, "units": 3}))

    assert answers[0]["data"] == ["success"]
    assert inventory(stored(server, sid)["user_object"])[code] == 5


def test_units_another_market_holds_are_not_free(server):
    """getUnavailableUnits(UNIT_IN_MARKET) and availableUnits count over all of the island's units: one already held
    by another market is not taken again."""
    client, sid = unit_market_save(server, island=2, held=1)
    code = INFANTRY.get("code")

    batch(client, market_action("add", {"item": code, "units": 2, "type": "buildable"}))

    after = stored(server, sid)
    assert held_on_island(after) == [980100, 980101]
    assert inventory(after["user_object"])[code] == 5 - 1


# UserService.useItem


def test_using_an_item_takes_one_from_the_inventory(server):
    """UI.tryUsePlayerEnergies: removeInventoryItem(code) (one) and TUseItem sends the code."""
    client, sid, _ = player_save(server, lambda user_object: inventory(user_object).update(EN1=2))

    answers = batch(client, ("UserService.useItem", ["EN1"]))

    assert answers[0]["errorType"] == 0
    assert player(stored(server, sid))["inventory"]["items"]["EN1"] == 1


def test_using_an_item_that_is_not_in_the_inventory_changes_nothing(server):
    """Player.removeInventoryItem: an item the inventory doesn't have is not taken (returns false)."""
    client, sid, _ = player_save(server)
    before = stored(server, sid)
    assert "EN1" not in player(before)["inventory"]["items"]

    answers = batch(client, ("UserService.useItem", ["EN1"]))

    assert answers[0]["errorType"] == CALL_FAILED
    assert stored(server, sid) == before


def test_bought_expansion_keys_go_to_the_inventory(server):
    """xk01 (expansionkey01: type consumable, subtype expansion, cost cash 2). Player.buyGameItem and
    Player.buyMultiRequirementItem (TBuyItems) add it to the inventory: addToInventory(code, amount). Only items of
    type expansion (x01..x03) are not kept in the inventory."""
    client, sid, _ = player_save(server)
    before = stored(server, sid)

    batch(client, ("UserService.buyItem", [{"code": "xk01", "useCash": True, "amount": 3}]))

    after = stored(server, sid)
    assert player(after)["cash"] == player(before)["cash"] - 3 * xml_cash("xk01")
    assert inventory(after["user_object"]).get("xk01", 0) == 3


def test_using_an_energy_item_gives_its_energy(server):
    """UI.tryUsePlayerEnergies: m_energy.energy += referenceItem.energyYield (not capped), removeInventoryItem(code),
    then TUseItem. EN1 (energy01): energyYield 1 in the XML."""
    def edit(user_object):
        inventory(user_object).update(EN1=1)
        user_object["userInfo"]["player"]["energy"] = 10
    client, sid, _ = player_save(server, edit)

    batch(client, ("UserService.useItem", ["EN1"]))

    assert player(stored(server, sid))["energy"] == 10 + int(ITEMS["EN1"].find("energyYield").text)


def test_an_energy_refill_is_paid(server):
    """EnergyRefillItem.refillAmount = energyMax - energy; UI.buyAndAddToInventory: Player.buyItem(ERX, useCash) takes
    EnergyRefillItem.cash = ceil(refillAmount * costMultiplierByType('energypurchase')) = refillAmount (no price tests:
    priceTestSettings {}), then TPurchaseEnergyRefill. The server used to fill the energy first and then take
    energyMax - energy = 0 cash."""
    def edit(user_object):
        user_object["userInfo"]["player"].update(energy=5, energyMax=25, cash=100)
    client, sid, _ = player_save(server, edit)

    batch(client, ("UserService.purchaseEnergyRefill", [{"code": "ERX", "useCash": True, "amount": 1}]))

    after = player(stored(server, sid))
    assert (after["energy"], after["cash"]) == (25, 100 - (25 - 5))


# UserService.setWorldName


def test_the_new_world_name_is_saved(server):
    """TRenameWorld.perform sends the name, the server keeps it as the world name."""
    client, sid, _ = player_save(server)

    answers = batch(client, ("UserService.setWorldName", ["Yeni Ülke"]))

    assert answers[0]["errorType"] == 0
    assert stored(server, sid)["user_object"]["userInfo"]["worldName"] == "Yeni Ülke"


ROAD = next(item for item in XML.find("items").findall("item") if item.get("name") == "Road")  # getRoadItem


def test_the_buy_xp_of_items_is_zero():
    """Player.buyItem: xp += getBuyXp(...) = max(floor(x * buyXpGainRatio), buyXpGainMin), both 0 here."""
    gamesettings = next(XML.iter("gamesettings"))
    assert (gamesettings.get("buyXpGainRatio"), gamesettings.get("buyXpGainMin")) == ("0", "0")


def test_a_new_road_segment_is_paid_once(server):
    """RoadTileSetManager.addSegmentHelper: TRoadBuy(roadList, count > 0) -> updateRoads, then
    Player.buyItem(Road, false): its coins once (quantity defaults to 1), however many tiles the segment covers."""
    client, sid, _ = player_save(server)
    coins = resources(stored(server, sid))["coins"]

    answers = batch(client, ("WorldService.updateRoads", [["5,5|5,9"], 5]))

    assert answers[0]["errorType"] == 0
    save = stored(server, sid)
    assert save["user_object"]["userInfo"]["world"]["roadData"] == ["5,5|5,9"]
    assert resources(save)["coins"] == coins - int(ROAD.find("cost").get("coins")) == coins - 20


def test_clearing_moving_and_selling_roads_costs_nothing(server):
    """RoadTileSetManager.clearAllRoads sends TRoadBuy([], 0) and buys nothing; moveSegment calls addSegmentHelper
    with true (no TRoadBuy, no buyItem; TRoadMove instead); TRoadSell has no resource effect in the client."""
    client, sid, _ = player_save(server)
    coins = resources(stored(server, sid))["coins"]

    batch(client, ("WorldService.moveRoad", [["6,6|6,9"]]), ("WorldService.sellRoad", [["6,6|6,8"]]),
          ("WorldService.updateRoads", [[], 0]))

    save = stored(server, sid)
    assert save["user_object"]["userInfo"]["world"]["roadData"] == []
    assert resources(save)["coins"] == coins


# PVPService.buyCrewRepelPosition

FRIEND_ASSIST = next(e for e in XML.iter("crewTemplate") if e.get("crew") == "PVPFriendAssist" and
                     e.get("experiment") is None)


def invaded_by(server, invader_uid, helpers=None):
    def edit(user_object):
        user_object["userInfo"]["player"]["cash"] = 50
        user_object["pvp"]["invaders"]["u" + str(invader_uid)] = {} if helpers is None else {"hIDs": helpers}
    return player_save(server, edit)


def helpers_of(save, invader_uid):
    return save["user_object"]["pvp"]["invaders"]["u" + str(invader_uid)].get("hIDs")


def test_the_friend_assist_crew_has_three_slots_and_no_price_of_its_own():
    """GameSettingsInit.getCrewTemplateCost returns 1 when no crewCostTemplate names the crew."""
    assert len(FRIEND_ASSIST.findall("position")) == 3
    assert not [e for e in XML.iter("crewCostTemplate") if e.get("crew") == "PVPFriendAssist"]


def test_buying_a_repel_slot_costs_1_cash_and_fills_a_slot(server):
    """PVPRepelGather.buyStaff: cash -= the slot's cost, m_crewInfo[index] = Player.FAKE_PLAYER_ID "-1";
    m_crewInfo is pvp.invaders["u" + uid].hIDs filled up with null to 3 (getSocialHelpersForInvasion)."""
    client, sid, _ = invaded_by(server, 4242)

    answers = batch(client, ("PVPService.buyCrewRepelPosition", ["4242"]))

    assert answers[0]["errorType"] == 0
    save = stored(server, sid)
    assert player(save)["cash"] == 49
    assert helpers_of(save, 4242) == ["-1", None, None]


def test_a_full_repel_crew_cannot_be_bought_more(server):
    client, sid, _ = invaded_by(server, 4242, [123, "-1", None])

    batch(client, *[("PVPService.buyCrewRepelPosition", ["4242"])] * 2)

    save = stored(server, sid)
    assert player(save)["cash"] == 49  # only the free slot was bought
    assert helpers_of(save, 4242) == [123, "-1", "-1"]


def test_a_repel_slot_of_an_invasion_that_is_gone_costs_nothing(server):
    client, sid, _ = invaded_by(server, 4242)

    batch(client, ("PVPService.buyCrewRepelPosition", ["999"]))

    save = stored(server, sid)
    assert player(save)["cash"] == 50 and helpers_of(save, 4242) is None


# PVPService.pillage


def invaded_save(server, visitor_sid):
    """Another player's save that the visitor invaded: pvp.invaders has 'u' + the visitor's zid."""
    _, sid, uid = player_save(server, lambda user_object: user_object["pvp"]["invaders"].update(
        {"u" + str(zid(visitor_sid)): {"pos": "10,10,0"}}))
    return sid, uid


def test_pillaging_marks_the_time_in_the_invaded_save(server):
    """PVPManager.doPillage sends TPVPPillage(hostPlayer.uid), m_hostID is a String, and sets pvpInfo.pillTS = serverTime / 1000: seconds,
    the invaded player's invader entry of the visitor gets that time."""
    client, sid, _ = player_save(server)
    host_sid, host_uid = invaded_save(server, sid)
    start = time.time()

    answers = batch(client, ("PVPService.pillage", [str(host_uid)]))

    assert answers[0]["errorType"] == 0
    invader = stored(server, host_sid)["user_object"]["pvp"]["invaders"]["u" + str(zid(sid))]
    assert start <= invader["pillTS"] <= time.time()
    assert invader["pos"] == "10,10,0"


def test_a_corrupt_save_of_someone_else_does_not_stop_a_pillage(server):
    """Calls that look for another player's save go through every save in save.db (get_saves). A save that is not a
    save game by validate_save (here one with no player, the save editor's 'Your savegame is corrupt.' case) is
    skipped there, as the friend list and the save dropdown already skip it (get_sessions_info,
    get_sessions_dropdown_info), so it does not break the call of another player."""
    new_save(server, user_object={"userInfo": {"worldName": "No player"}}, quests=[])
    client, sid, _ = player_save(server)
    host_sid, host_uid = invaded_save(server, sid)

    answers = batch(client, ("PVPService.pillage", [str(host_uid)]))

    assert answers[0]["errorType"] == 0
    assert "pillTS" in stored(server, host_sid)["user_object"]["pvp"]["invaders"]["u" + str(zid(sid))]


def test_pillaging_a_save_the_visitor_did_not_invade_changes_nothing(server):
    client, sid, _ = player_save(server)
    host_client, host_sid, host_uid = player_save(server)
    before = stored(server, host_sid)

    answers = batch(client, ("PVPService.pillage", [str(host_uid)]))

    assert answers[0]["errorType"] == CALL_FAILED
    assert stored(server, host_sid) == before


# WorldService.loadWorld


def load_world(uid):
    return [str(uid), "home", 0, {}]  # TWorldLoad.perform, VISIT_MODE_NONE 0


def test_loading_the_own_world_gives_the_save(server):
    """TWorldLoad.perform sends [m_userId.toString(), m_mapName 'home', m_pvpMode, m_dbg]: for the player's own uid
    the answer is the save's own userInfo: its player too (here with xp 4321 and 77 cash, a new player has neither)."""
    def edit(user_object):
        user_object["userInfo"]["player"].update(xp=4321, cash=77)
    client, sid, uid = player_save(server, edit)
    before = stored(server, sid)

    answers = batch(client, ("WorldService.loadWorld", load_world(uid)))

    data = answers[0]["data"]
    assert data["worldName"] == before["user_object"]["userInfo"]["worldName"]
    assert data["world"]["objects"] == before["user_object"]["userInfo"]["world"]["objects"]
    assert (data["player"]["uid"], data["player"]["xp"], data["player"]["cash"]) == (uid, 4321, 77)
    assert stored(server, sid)["user_object"]["userInfo"]["world"] == before["user_object"]["userInfo"]["world"]


def test_visiting_an_ally_shows_its_island(server):
    """An ally of allies/: its island file's objects, roads and world name (read here from the file itself)."""
    with open(os.path.join(HERE, "..", "allies", "AcidCaos-island.json"), encoding="utf-8") as f:
        island = json.load(f)
    uid = island["info"]["uid"] if island["info"] else island["friend"]["uid"]
    client, sid, _ = player_save(server)

    answers = batch(client, ("WorldService.loadWorld", load_world(uid)))

    data = answers[0]["data"]
    assert data["player"]["uid"] == uid
    assert data["world"]["objects"] == island["objects"]
    if "worldName" in island:
        assert data["worldName"] == island["worldName"]


def test_visiting_another_local_save_shows_its_world(server):
    other_client, other_sid, other_uid = player_save(server)
    batch(other_client, ("UserService.setWorldName", ["Komşu"]))
    other = stored(server, other_sid)
    client, sid, _ = player_save(server)

    answers = batch(client, ("WorldService.loadWorld", load_world(other_uid)))

    data = answers[0]["data"]
    assert data["player"]["uid"] == other_uid
    assert data["worldName"] == "Komşu"
    assert data["world"]["objects"] == other["user_object"]["userInfo"]["world"]["objects"]
    assert stored(server, other_sid) == other  # a visit doesn't change the visited save


# VisitorService.help / accept / decline


ROCK_ID = 990002


def rock_save(server, help_requests=None):
    """A save with a rock (XML S17 rock01, subtype rock, DefaultPropStateMachine) in its world, in state 0 'placed':
    clickNext 1, visitorHelpType 'clear'; and these help requests of visitors."""
    def edit(user_object):
        world_objects(user_object).append({"id": ROCK_ID, "itemName": ITEMS["S17"].get("name"),
                                           "position": "30,30,0", "referenceItem": None, "state": 0, "lastUpdated": 0})
        if help_requests is not None:
            user_object["visitorHelpRequests"] = help_requests
    return player_save(server, edit)


def test_helping_a_neighbor_asks_it_to_accept_and_rewards_the_visitor(server):
    """TVisitorHelp sends [m_neighborID (String), m_objID (int), the state's visitorHelpType]. The neighbor's save keeps the help
    for it to accept (visitorHelpRequests[visitor zid] = object ids, comma separated). The visitor gets the
    visitorRewards reward 'clear' + the item's subtype: clearrock, coins 25 and socialXpGood 1 in the XML."""
    _, host_sid, host_uid = rock_save(server)
    client, sid, _ = player_save(server)
    before = stored(server, sid)
    [reward] = [e for e in XML.find("visitorRewards").findall("reward") if e.get("name") == "clear" +
                ITEMS["S17"].get("subtype")]

    answers = batch(client, ("VisitorService.help", [str(host_uid), ROCK_ID, "clear"]))

    assert answers[0]["errorType"] == 0
    after = stored(server, sid)
    assert resources(after) == dict(resources(before), coins=resources(before)["coins"] + int(reward.get("coins")))
    assert player(after)["socialXpGood"] == player(before)["socialXpGood"] + int(reward.get("socialXpGood"))
    host = stored(server, host_sid)
    assert host["user_object"]["visitorHelpRequests"] == {str(zid(sid)): str(ROCK_ID)}
    rock = next(e for e in host["user_object"]["userInfo"]["world"]["objects"] if e["id"] == ROCK_ID)
    assert rock["state"] == 0  # the owner's world changes when the owner accepts


def test_more_help_of_the_same_visitor_is_added(server):
    _, host_sid, host_uid = rock_save(server)
    client, sid, _ = player_save(server)

    batch(client, ("VisitorService.help", [str(host_uid), ROCK_ID, "clear"]))
    batch(client, ("VisitorService.help", [str(host_uid), ROCK_ID, "clear"]))

    assert stored(server, host_sid)["user_object"]["visitorHelpRequests"] == {
        str(zid(sid)): str(ROCK_ID) + "," + str(ROCK_ID)}


def test_accepted_help_clears_the_rock(server):
    """TVisitorAccept sends [m_neighborID] (String), the visitor: the helped objects make their click as if the owner made it, without its
    energy cost. DefaultPropStateMachine: 0 clickNext 1, 1 and 2 autoNext after 0s, so the rock is in
    clearedState 3 (dormant); the help is used up."""
    machine = next(e for e in XML.find("stateMachines").findall("stateMachine")
                   if e.get("name") == "DefaultPropStateMachine")
    client, sid, _ = rock_save(server, {"12345": str(ROCK_ID)})
    before = stored(server, sid)

    answers = batch(client, ("VisitorService.accept", ["12345"]))

    assert answers[0]["errorType"] == 0
    after = stored(server, sid)
    assert after["user_object"]["visitorHelpRequests"] == {}
    rock = next(e for e in after["user_object"]["userInfo"]["world"]["objects"] if e["id"] == ROCK_ID)
    assert str(rock["state"]) == machine.get("clearedState")
    assert player(after)["energy"] == player(before)["energy"]


TOWN_HALL_ID = 990003
TOWN_HALL_MACHINE = next(e for e in XML.find("stateMachines").findall("stateMachine")
                         if e.get("name") == ITEMS["C01"].find("stateMachineValues").get("stateMachineName"))
MATURING = next(e for e in TOWN_HALL_MACHINE.findall("state") if e.get("visitorHelpType") == "speedup")


def town_hall_save(server, started, help_requests):
    """A Town Hall (C01) in its maturing state (SimpleAuto, a BehaviorState with a timer), started that many ms ago."""
    def edit(user_object):
        world_objects(user_object).append({"id": TOWN_HALL_ID, "itemName": ITEMS["C01"].get("name"),
                                           "position": "40,40,0", "referenceItem": None,
                                           "state": int(MATURING.get("stateName")), "lastUpdated": started})
        user_object["visitorHelpRequests"] = help_requests
    return player_save(server, edit)


def town_hall(save):
    return next(e for e in save["user_object"]["userInfo"]["world"]["objects"] if e["id"] == TOWN_HALL_ID)


def test_the_speedup_help_is_a_fifth_of_the_town_halls_day():
    assert (MATURING.get("stateName"), MATURING.get("duration"), MATURING.get("autoNext")) == ("8", "1d", "9")
    assert next(XML.iter("gamesettings")).get("friendVisitSpeedupAmountPercent") == "0.20"


def test_accepted_speedup_help_leaves_the_timer_to_the_clients_speedup(server):
    """BehaviorState.onVisitorHelpRedeemed: a visitorHelpType "speedup" state with a timer is not clicked; the
    client speeds it up (performSpeedup) and sends TVisitorHelpSpeedup, which moves the timer's start back by
    friendVisitSpeedupAmountPercent of the state's duration (ServerTimeProgressionHelper.setProgress)."""
    started = (time.time() - 3600) * 1000  # one hour into the day
    client, sid, _ = town_hall_save(server, started, {"12345": str(TOWN_HALL_ID)})

    answers = batch(client, ("VisitorService.accept", ["12345"]),
                    ("WorldService.performAction", ["visitorSpeedup", {"id": TOWN_HALL_ID, "position": "40,40,0",
                                                                       "itemName": ITEMS["C01"].get("name")},
                                                    {"neighborID": "12345", "elapsed": 3600000}]))

    assert [a["errorType"] for a in answers] == [0, 0]
    hall = town_hall(stored(server, sid))
    assert hall["state"] == int(MATURING.get("stateName"))  # still maturing: 1 h + 20 % of 24 h < 24 h
    assert hall["lastUpdated"] == pytest.approx(started - 0.20 * 24 * 3600 * 1000)


def test_no_more_speedup_once_the_time_is_up(server):
    """Started 20 h ago: the first 20 % of the day takes the timer past its end, so the client moves on to the mature
    state (the server when the object is next used); a second speedup then finds no running timer."""
    started = (time.time() - 20 * 3600) * 1000
    client, sid, _ = town_hall_save(server, started, {})
    speedup = ("WorldService.performAction", ["visitorSpeedup", {"id": TOWN_HALL_ID, "position": "40,40,0",
                                                                 "itemName": ITEMS["C01"].get("name")},
                                              {"neighborID": "12345", "elapsed": 0}])

    answers = batch(client, speedup, speedup)

    assert [a["errorType"] for a in answers] == [0, 0]
    assert town_hall(stored(server, sid))["lastUpdated"] == pytest.approx(started - 0.20 * 24 * 3600 * 1000)


def test_accepted_help_on_a_finished_timer_is_a_click(server):
    """The maturing day is over: the client is in the mature state (visitorHelpType tax, a SimpleClickState), so
    accepting the help collects it like the owner's click: 10 harvesting, then 8 maturing again."""
    client, sid, _ = town_hall_save(server, (time.time() - 25 * 3600) * 1000, {"12345": str(TOWN_HALL_ID)})
    harvesting = next(e for e in TOWN_HALL_MACHINE.findall("state") if e.get("label") == "harvesting")
    before = stored(server, sid)

    answers = batch(client, ("VisitorService.accept", ["12345"]))

    assert answers[0]["errorType"] == 0
    after = stored(server, sid)
    assert resources(after)["coins"] == resources(before)["coins"] + int(harvesting.get("coins")) == \
        resources(before)["coins"] + 1000
    assert str(town_hall(stored(server, sid))["state"]) == MATURING.get("stateName")  # 9 -> 10 -> 8, a new day


def test_declined_help_changes_only_the_requests(server):
    client, sid, _ = rock_save(server, {"12345": str(ROCK_ID), "678": str(ROCK_ID)})
    before = stored(server, sid)

    answers = batch(client, ("VisitorService.decline", ["12345"]))

    assert answers[0]["errorType"] == 0
    after = stored(server, sid)
    assert after["user_object"]["visitorHelpRequests"] == {"678": str(ROCK_ID)}
    assert after["user_object"]["userInfo"] == before["user_object"]["userInfo"]


def client_scalar(scalar, n):
    """ExpansionItem.getAmount: result = 1; while (n > 0) { result = result * scalar; n-- }; return cost * result."""
    result = 1.0
    for _ in range(n):
        result = result * scalar
    return result


def test_the_first_expansion_costs_its_xml_price(server):
    """GMExpansion.buyExpansion -> Player.buyItem(x01, false, 1): resourceCosts (coins) and itemCosts (xk01),
    each cost * scalar^n with n = expansions.numBitsSet() - number of startingExpansionIndexes (bits before the new
    one). A new save has only the 6 starting bits, so n = 0: <cost coins="5000"/><itemcost xk01="10"/>."""
    item = ITEMS["x01"]
    coins, keys = int(item.find("cost").get("coins")), int(item.find("itemcost").get("xk01"))
    client, sid, _ = player_save(server, lambda user_object: inventory(user_object).update(xk01=keys))
    before = stored(server, sid)

    batch(client, ("UserService.buyExpansion", [{"code": "x01", "useCash": False, "amount": 1, "index": 37,
                                                 "skipInventory": 1}]))

    after = stored(server, sid)
    assert resources(after)["coins"] == resources(before)["coins"] - coins
    assert inventory(after["user_object"]).get("xk01", 0) == 0


def test_the_fourth_expansion_costs_more_by_the_xml_scalars(server):
    """Same call with 3 extra open expansions (n = 3): coins int(5000 * 1.2^3), keys int(10 * 1.005^3); scalars
    expansionResourceScalar / expansionItemScalar from the settings XML, multiplied one by one like the client."""
    settings = XML.find("gamesettings")
    resource_scalar, item_scalar = (float(settings.get(k)) for k in ("expansionResourceScalar", "expansionItemScalar"))
    item = ITEMS["x01"]
    coins, keys = int(item.find("cost").get("coins")), int(item.find("itemcost").get("xk01"))
    want_coins = int(coins * client_scalar(resource_scalar, 3))
    want_keys = int(keys * client_scalar(item_scalar, 3))
    assert (want_coins, want_keys) == (8640, 10)  # by hand: 5000 * 1.728 = 8640, 10 * 1.0150 = 10.15 -> 10

    def edit(user_object):
        inventory(user_object).update(xk01=20)
        words = user_object["userInfo"]["player"]["expansions"]["data"]
        for index in (37, 38, 39):  # three more than the starting ones
            words[index >> 5] |= 1 << (index & 31)
    client, sid, _ = player_save(server, edit)
    before = stored(server, sid)

    batch(client, ("UserService.buyExpansion", [{"code": "x01", "useCash": False, "amount": 1, "index": 40,
                                                 "skipInventory": 1}]))

    after = stored(server, sid)
    assert resources(before)["coins"] - resources(after)["coins"] == want_coins
    assert 20 - inventory(after["user_object"]).get("xk01", 0) == want_keys


def test_an_expansion_takes_no_keys_when_there_are_not_enough(server):
    """Player.removeInventoryItem(code, amount) subtracts only if inventory[code] >= amount, otherwise it changes
    nothing; the coins are still taken (resourceCosts come first in Player.buyItem). 9 keys < 10."""
    client, sid, _ = player_save(server, lambda user_object: inventory(user_object).update(xk01=9))
    before = stored(server, sid)

    batch(client, ("UserService.buyExpansion", [{"code": "x01", "useCash": False, "amount": 1, "index": 37,
                                                 "skipInventory": 1}]))

    after = stored(server, sid)
    assert inventory(after["user_object"])["xk01"] == 9
    assert resources(after)["coins"] == resources(before)["coins"] - int(ITEMS["x01"].find("cost").get("coins"))


def test_a_bought_quest_task_costs_the_cash_the_client_took(server):
    """QuestDetailsPopup.buyTask (and the other buyTask popups): cash -= cost (the task's getDynamicSkipCost), then
    TBuyQuestTask sends {name, taskIndex, cost} with that same cost."""
    client, sid, _ = player_save(server)
    before = stored(server, sid)

    answers = batch(client, ("UserService.buyQuestTask", [{"name": "Q0001", "taskIndex": 0, "cost": 7}]))

    assert answers[0]["errorType"] == 0
    assert player(stored(server, sid))["cash"] == player(before)["cash"] - 7


def test_a_repel_answer_for_an_invader_already_gone_changes_nothing(server):
    """TAcceptFriendRepel / TRejectFriendRepel send the invader id (String). An answer that comes after the invasion
    is already gone (a second click, an old popup) must not fail the whole request of the client."""
    client, sid, _ = player_save(server)
    before = stored(server, sid)

    answers = batch(client, ("PVPService.acceptFriendRepel", ["424242"]), ("PVPService.rejectFriendRepel", ["424242"]))

    assert [a["errorType"] for a in answers] == [0, 0]
    assert player(stored(server, sid))["cash"] == player(before)["cash"]


def test_a_repel_challenge_of_a_neighbor_without_a_save_answers_none(server):
    """PVPService.retrieveNeighborRepelChallenge(neighbor uid, invader uid): the allies/ neighbor islands (uid 131,
    TheDevs-island.json) have no save, so there is no invasion of them to repel: data None, not a failed request."""
    client, sid, _ = player_save(server)

    answers = batch(client, ("PVPService.retrieveNeighborRepelChallenge", [131, 900000000001]))

    assert answers[0]["errorType"] == 0 and answers[0]["data"] is None


MANA_VALUES = XML.find("manaValues")


def client_mana_cap(level):
    """PlayerMana.updateCap with no empires_support_units_mana_maxcap variant (ExperimentsManager.getExperimentValue
    takes values[0]): below manaStartingLevel the cap stays 0, else
    min(maxcap, int((level - manaStartingLevel) / manaCapLevelJump) * manaCapLevelIncrease + start)."""
    settings = XML.find("gamesettings")
    start_level = int(settings.get("manaStartingLevel"))
    if level < start_level:
        return 0
    start = int(MANA_VALUES.get("exp_su_mana_maxcap_start").split(",")[0])
    most = int(MANA_VALUES.get("exp_su_mana_maxcap_max").split(",")[0])
    return min(most, int((level - start_level) / int(settings.get("manaCapLevelJump")))
               * int(settings.get("manaCapLevelIncrease")) + start)


@pytest.mark.parametrize("level, mana, gets", [(40, 3, True), (40, 10, False), (85, 14, True), (85, 15, False), (19, 0, False)])
def test_a_mana_item_gives_its_mana_below_the_cap(server, level, mana, gets):
    """UI.tryUsePlayerEnergies: PlayerMana.give(manaYield) adds only while value < cap (allowGive), the item is taken
    either way, then TUseItem. MA2 (mana02): manaYield 2. Caps by hand: level 40 -> int(20 / 4) + 5 = 10,
    level 85 -> min(15, int(65 / 4) + 5 = 21) = 15, level 19 -> 0."""
    assert (client_mana_cap(40), client_mana_cap(85), client_mana_cap(19)) == (10, 15, 0)

    def edit(user_object):
        user_object["userInfo"]["player"]["level"] = level
        user_object["userInfo"]["player"]["mana"] = {"value": mana}
        inventory(user_object)["MA2"] = 1
    client, sid, _ = player_save(server, edit)

    batch(client, ("UserService.useItem", ["MA2"]))

    after = player(stored(server, sid))
    assert after["mana"]["value"] == mana + (int(ITEMS["MA2"].find("manaYield").text) if gets else 0)
    assert after["inventory"]["items"].get("MA2", 0) == 0


@pytest.mark.parametrize("mana", [3, 10, 25])
def test_a_mana_refill_fills_to_the_cap_for_twice_the_mana_in_cash(server, mana):
    """BuyManaCard.refillamount = cap - value; ManaRefillItem.cash = ceil(amount * 1) * ManaItem.getCashMultiplier,
    exp_su_mana_cost values[0] = 2 (no empires_support_units_mana_cost variant); PlayerMana.give fills it. Level 40:
    cap 10 (see client_mana_cap): 3 -> 10 for 14 cash; at or above the cap nothing is bought."""
    def edit(user_object):
        user_object["userInfo"]["player"]["level"] = 40
        user_object["userInfo"]["player"]["mana"] = {"value": mana}
    client, sid, _ = player_save(server, edit)
    before = player(stored(server, sid))
    cap = client_mana_cap(40)
    refill = max(0, cap - mana)
    multiplier = int(MANA_VALUES.get("exp_su_mana_cost").split(",")[0])

    batch(client, ("UserService.purchaseManaRefill", [{}]))

    after = player(stored(server, sid))
    assert after["mana"]["value"] == mana + refill
    assert after["cash"] == before["cash"] - refill * multiplier
    assert (refill * multiplier, mana + refill) == {3: (14, 10), 10: (0, 10), 25: (0, 25)}[mana]


@pytest.mark.parametrize("code", ["H22", "BB07"])
def test_selling_a_building_pays_its_sell_price_in_coins(server, code):
    """GMSell.sellOrClearObject (sell, not clear): executeSell(GameItem.sellPrice) -> player.coins += it, then TSell.
    GameItem.sellPrice: floor(cost coins * sellBackRatio) if it costs coins, else floor(cash * cashCoinsBackRatio).
    H22 Small Stilt House: 200 coins * 0.05 = 10; BB07 Small Library: 20 cash * 1.5 = 30 coins."""
    settings = XML.find("gamesettings")
    cost = ITEMS[code].find("cost")
    price = int(int(cost.get("coins")) * float(settings.get("sellBackRatio"))) if cost.get("coins") else \
        int(int(cost.get("cash")) * float(settings.get("cashCoinsBackRatio")))
    assert price == {"H22": 10, "BB07": 30}[code]
    client, sid, _ = player_save(server, lambda user_object: world_objects(user_object).append(
        {"id": 990101, "itemName": ITEMS[code].get("name"), "position": "44,44,0", "referenceItem": None, "state": 0}))
    before = stored(server, sid)

    answers = batch(client, ("WorldService.performAction",
                             ["sell", {"id": 990101, "position": "44,44,0", "itemName": ITEMS[code].get("name")}, []]))

    assert answers[0]["errorType"] == 0
    after = stored(server, sid)
    assert resources(after)["coins"] == resources(before)["coins"] + price
    assert not any(o["id"] == 990101 for o in world_objects(after["user_object"]))



def test_selling_an_object_that_shares_its_position_removes_that_object(server):
    """TSell (signedWorldAction("sell")) sends the sold object's save object with its id. Real saves have objects on
    the same position (savespack: rock02 1001 and Green Wall 02 10447 on 66,79,0). The rock comes first in the list;
    selling the building on it must remove the building (else it came back after a reload) and keep the rock."""
    wall, rock = ITEMS["H22"].get("name"), "rock02"
    client, sid, _ = player_save(server, lambda user_object: world_objects(user_object).extend([
        {"id": 990201, "itemName": rock, "position": "66,79,0", "referenceItem": None, "state": 0},
        {"id": 990202, "itemName": wall, "position": "66,79,0", "referenceItem": None, "state": 0}]))

    batch(client, ("WorldService.performAction", ["sell", {"id": 990202, "position": "66,79,0", "itemName": wall}, []]))

    ids = [o["id"] for o in world_objects(stored(server, sid)["user_object"])]
    assert 990202 not in ids and 990201 in ids


def test_a_sell_whose_id_is_elsewhere_sells_the_object_on_the_position(server):
    """An id the client holds that names another object somewhere else (ids drifted) must not sell that one: the
    object on the sold position goes, as the position match did before."""
    house = ITEMS["H22"].get("name")
    client, sid, _ = player_save(server, lambda user_object: world_objects(user_object).extend([
        {"id": 990301, "itemName": house, "position": "10,10,0", "referenceItem": None, "state": 0},
        {"id": 990302, "itemName": house, "position": "44,44,0", "referenceItem": None, "state": 0}]))

    batch(client, ("WorldService.performAction", ["sell", {"id": 990301, "position": "44,44,0", "itemName": house}, []]))

    ids = [o["id"] for o in world_objects(stored(server, sid)["user_object"])]
    assert 990301 in ids and 990302 not in ids

@pytest.mark.parametrize("done, cost", [(0.1, 10), (0.3, 8), (0.6, 5), (0.9, 3)])
def test_a_speedup_costs_the_share_of_its_speedup_item_by_the_time_left(server, done, cost):
    """AutoDialogState.onFinish: player.buyItem(speedup item, useCash true), then TSpeedup. SpeedupScreen takes the
    item from the reference item's speedUp: XD01 (research Damage01) -> SP1, <cost cash="10"/>. SpeedupItem.cash with
    f = elapsed / duration: ceil(10) below 0.25, ceil(10 * 0.75) = 8 below 0.5, ceil(10 * 0.5) = 5 below 0.75,
    ceil(10 * 0.25) = 3 below 1. Z22 (Army Research Lab) waits 1h in state 9 for XD01 ($MaturingDuration 1h)."""
    assert ITEMS["XD01"].get("speedUp") == "SP1" and ITEMS["SP1"].find("cost").get("cash") == "10"
    hour = 3600 * 1000

    def edit(user_object):
        world_objects(user_object).append({"id": 990201, "itemName": ITEMS["Z22"].get("name"), "position": "46,46,0",
                                           "referenceItem": "XD01", "state": 9,
                                           "lastUpdated": time.time() * 1000 - done * hour})
    client, sid, _ = player_save(server, edit)
    before = stored(server, sid)

    batch(client, ("WorldService.performAction",
                   ["speedUp", {"id": 990201, "position": "46,46,0", "itemName": ITEMS["Z22"].get("name")},
                    [{"elapsed": done * hour}]]))

    assert player(stored(server, sid))["cash"] == player(before)["cash"] - cost


SPEEDUPS = [(row.get("minDuration"), row.get("maxDuration"), int(row.get("cash")))
            for row in XML.find("speedups").findall("speedup")]


@pytest.mark.parametrize("done_minutes, cost", [(30, 12), (110, 3), (119.5, 1)])
def test_a_speedup_without_a_speedup_item_costs_by_the_time_left(server, done_minutes, cost):
    """SpeedupScreen.onLoadComplete: a reference item without speedUp (SK5, a 2h unit contract here) gets
    new SpeedupItem(null), whose cash is ceil(getCashAmountFromDurationMilliseconds(duration - elapsed)): the cash
    of the <speedups> row with minDuration <= time left < maxDuration. 90m left: 60m-240m -> 12; 10m: 5m-15m -> 3;
    30s: 0s-5m -> 1."""
    assert not ITEMS["SK5"].get("speedUp")
    assert ("60m", "240m", 12) in SPEEDUPS and ("5m", "15m", 3) in SPEEDUPS and ("0s", "5m", 1) in SPEEDUPS
    minute = 60 * 1000

    def edit(user_object):
        world_objects(user_object).append({"id": 990301, "itemName": ITEMS["R01"].get("name"), "position": "48,48,0",
                                           "referenceItem": "SK5", "state": 9,
                                           "lastUpdated": time.time() * 1000 - done_minutes * minute})
    client, sid, _ = player_save(server, edit)
    before = stored(server, sid)

    batch(client, ("WorldService.performAction",
                   ["speedUp", {"id": 990301, "position": "48,48,0", "itemName": ITEMS["R01"].get("name")},
                    [{"elapsed": done_minutes * minute}]]))

    assert player(stored(server, sid))["cash"] == player(before)["cash"] - cost


def test_a_speedup_with_exactly_five_minutes_left_is_in_the_five_minute_row(server, monkeypatch):
    """getCashAmountFromDurationMilliseconds takes the row with minDuration <= time left < maxDuration: exactly 5m
    left is the 5m-15m row (3 cash), not 0s-5m (1). The server's clock is pinned so that 115 of the 120 minutes
    have gone."""
    now = 1_800_000_000.0

    class Clock(empires_server.datetime):
        @classmethod
        def now(cls, tz=None):
            return empires_server.datetime.fromtimestamp(now, tz)
    monkeypatch.setattr(empires_server, "datetime", Clock)

    def edit(user_object):
        world_objects(user_object).append({"id": 990302, "itemName": ITEMS["R01"].get("name"), "position": "48,50,0",
                                           "referenceItem": "SK5", "state": 9,
                                           "lastUpdated": (now - 115 * 60) * 1000})
    client, sid, _ = player_save(server, edit)
    before = stored(server, sid)

    batch(client, ("WorldService.performAction",
                   ["speedUp", {"id": 990302, "position": "48,50,0", "itemName": ITEMS["R01"].get("name")},
                    [{"elapsed": 115 * 60 * 1000}]]))

    assert player(stored(server, sid))["cash"] == player(before)["cash"] - 3


def research_save(server, research, done_minutes, object_id):
    """R01 running SK5 (a 2h unit contract in state 9, autoNext 10), done_minutes into it, with research on SK5."""
    def edit(user_object):
        user_object["userInfo"]["world"]["research"] = research
        world_objects(user_object).append({"id": object_id, "itemName": ITEMS["R01"].get("name"),
                                           "position": "50,%d,0" % (object_id % 100), "referenceItem": "SK5",
                                           "state": 9, "lastUpdated": time.time() * 1000 - done_minutes * 60 * 1000})
    return player_save(server, edit)


@pytest.mark.parametrize("research, collected", [({"SK5": ["XT01"]}, True), ({}, False)])
def test_build_time_research_shortens_the_contract_on_the_server_too(server, research, collected):
    """BehaviorState.startProgressTimer: with a reference item (SK5) and no clientDuration, the state's duration is
    WorldUpgradeManager.getModifiedDuration(the research on SK5): XT01 (BuildTime01) <modifier reduceBuildTime="25"
    percent="true"/> -> 2h - 2h * 25 / 100 = 90m. After 100 minutes the client shows the contract ready (state 10)
    and a click collects it (10 -> 11, autoNext -> 8); without the research 100 < 120 minutes and nothing moves."""
    modifier = ITEMS["XT01"].find("modifier")
    assert (modifier.get("reduceBuildTime"), modifier.get("percent")) == ("25", "true")
    object_id = 990401 if collected else 990402
    client, sid, _ = research_save(server, research, 100, object_id)

    batch(client, ("WorldService.performAction",
                   ["setState", {"id": object_id, "position": "50,%d,0" % (object_id % 100),
                                 "itemName": ITEMS["R01"].get("name")}, [{"referenceItem": "SK5"}]]))

    state = next(o for o in world_objects(stored(server, sid)["user_object"]) if o["id"] == object_id)["state"]
    assert int(state) == (8 if collected else 9)


@pytest.mark.parametrize("research, cost", [({"SK5": ["XT01"]}, 6), ({}, 12)])
def test_a_speedup_counts_the_time_left_with_the_build_time_research(server, research, cost):
    """SpeedupItem(null) prices the time left = actionDuration - elapsed, and actionDuration is the modified one:
    55 minutes into SK5, 90m - 55m = 35m left with XT01 (15m-60m row: 6 cash), 120m - 55m = 65m without
    (60m-240m row: 12 cash)."""
    object_id = 990403 if research else 990404
    client, sid, _ = research_save(server, research, 55, object_id)
    before = stored(server, sid)

    batch(client, ("WorldService.performAction",
                   ["speedUp", {"id": object_id, "position": "50,%d,0" % (object_id % 100),
                                "itemName": ITEMS["R01"].get("name")}, [{"elapsed": 55 * 60 * 1000}]]))

    assert player(stored(server, sid))["cash"] == player(before)["cash"] - cost


def test_a_state_with_its_own_client_duration_keeps_it(server):
    """BehaviorState.startProgressTimer modifies the duration only when the state has no clientDuration
    (hasClientDuration(m_data)); WorldUpgradeManager.getModifiedDuration steps are ints (convert_i): 90s at 25%
    is 67s, not 67.5s."""
    import state_machine
    with server.test_request_context():
        empires_server.session["user_object"] = {"userInfo": {"world": {"research": {"SK5": ["XT01"]}}}}
        obj = {"id": 1, "itemName": ITEMS["R01"].get("name"), "referenceItem": "SK5"}
        assert state_machine.modified_duration(obj, {"-stateName": "9", "-clientDuration": "2.0s"}, 7200) == 7200
        assert state_machine.modified_duration(obj, {"-stateName": "9"}, 7200) == 5400
        assert state_machine.modified_duration(obj, {"-stateName": "9"}, 90) == 67
        assert state_machine.modified_duration(dict(obj, referenceItem=None), {"-stateName": "9"}, 7200) == 7200


def test_unlocking_a_contract_charges_the_clients_price_and_lists_it_once(server):
    """UI.onMarketUnlockContract -> Player.unlockContract(item) with the defaults (not free, add to inventory) then
    TPurchaseContractUnlock {itemCode, stats}. Player.unlockContract: cash -= GameItem.contractCost, addToInventory(code,
    1), and unlockedContracts gets the code only if indexOf is -1. contractCost = UnitContractUnlockManager
    .unlockContractCost: item cash * multiple; multiple is gameSettings contractUnlockMultiple (4) for a unit that is
    not a mega unit and has no contractMultiple (U05, cash 22, no requiredDate: no LE discount)."""
    item = ITEMS["U05"]
    assert item.find("contractMultiple") is None and item.find("requiredDate") is None
    cost = int(item.find("cost").get("cash")) * int(XML.find("gamesettings").get("contractUnlockMultiple"))
    assert cost == 22 * 4
    client, sid, _ = player_save(server, lambda user_object: user_object["userInfo"]["player"].update(
        cash=500, unlockedContracts=[]))

    for _ in range(2):  # a second purchase (the MOTD path can repeat it): charged and stocked again, listed once
        batch(client, ("UserService.purchaseContractUnlock", [{"itemCode": "U05", "stats": {}}]))

    after = player(stored(server, sid))
    assert after["cash"] == 500 - 2 * cost
    assert after["inventory"]["items"].get("U05") == 2
    assert after["unlockedContracts"] == ["U05"]


@pytest.mark.parametrize("building, contract", [("Z22", "XR01"), ("R02", "Q22"), ("R02", "Q01")])
def test_starting_a_contract_pays_cash_only_when_the_item_costs_only_cash(server, building, contract):
    """DialogState.buy / ResearchDialogState.onUpgradeSelected: Player.buyItem(item, useCash) with useCash =
    GameItem.usesCashOnly (cash and every resource cost 0), then TSetState {referenceItem}; the client pays locally.
    XR01 Shields01 (cash 15) and Q22 oil1_EP (coins 0, cash 6) cost cash; Q01 oil1 (coins 100) costs coins."""
    cost = {k: int(v) for k, v in ITEMS[contract].find("cost").attrib.items()}
    cash_only = cost.get("cash", 0) > 0 and not any(v for k, v in cost.items() if k != "cash")
    assert cash_only == (contract != "Q01")
    object_id = 990501
    client, sid, _ = player_save(server, lambda user_object: (
        user_object["userInfo"]["player"].update(cash=500),
        world_objects(user_object).append({"id": object_id, "itemName": ITEMS[building].get("name"),
                                           "position": "52,52,0", "referenceItem": None, "state": "8"})))
    before = stored(server, sid)

    batch(client, ("WorldService.performAction",
                   ["setState", {"id": object_id, "position": "52,52,0", "itemName": ITEMS[building].get("name")},
                    [{"referenceItem": contract}]]))

    after = stored(server, sid)
    assert player(after)["cash"] == 500 - (cost["cash"] if cash_only else 0)
    assert resources(after)["coins"] == resources(before)["coins"] - (0 if cash_only else cost.get("coins", 0))


# UserService.buyBack and WorldService.reviveUnits (a battle's lost units)

BATTLE_PARAMS = {"fleet": "fleet2_1", "target": "fleet3_1", "map": None}


def battle_save(server, player_codes, enemy_code="U01", experiments=None):
    """A save in a battle whose player units each have 1 strength left (the enemy's first hit kills the one it
    attacks); returns the client and the save id."""
    import battle_engine
    import client_settings as rules

    def edit(user_object):
        user_object["userInfo"]["player"].update(level=1, cash=1000)
        user_object["userInfo"]["world"]["research"] = {}
        user_object.setdefault("experiments", {}).update(experiments or {})
    client, sid, _ = player_save(server, edit)
    with client.session_transaction() as save:
        save["fleets"] = {"fleet2_1": [code + ",,,," for code in player_codes], "fleet3_1": [{"-" + enemy_code: "1"}]}
        save["battle"] = ([1] * len(player_codes), [rules.strength(enemy_code)], [], battle_engine.BattleContext())
    return client, sid


def no_discount(code):
    assert ITEMS[code].find("requiredDate") is None  # GameItem.getModifiedCash gives limited editions a discount


def test_buying_back_all_lost_units_takes_their_cash_and_gives_them_back(server):
    """BattleBasePopup.buyAllBack: addToInventory(unit) for each lost unit, one TBuyBack(null, isSurvivalMode) each
    (the unit code is not sent), then Player.buyBackItems takes getModifiedCash(1) = the XML cash of each (the
    multiplier of buyBackSettings {} is 1). The server must lose the same cash and have the units after a reload."""
    codes = ["U05", "U01"]
    for code in codes:
        no_discount(code)
    client, sid = battle_save(server, codes)
    for _ in codes:  # the enemy kills one unit a turn
        batch(client, ("WorldService.resolveBattle", [dict(BATTLE_PARAMS)]))
    before = stored(server, sid)
    assert before["battle"] is None  # all lost

    answers = batch(client, *[("UserService.buyBack", [{"uic": None, "isSurvivalMode": False, "questId": None}])] * 2)

    assert [a["errorType"] for a in answers] == [0, 0]
    after = stored(server, sid)
    assert player(after)["cash"] == player(before)["cash"] - sum(xml_cash(code) for code in codes)
    assert player(after)["inventory"]["items"] == dict(player(before)["inventory"]["items"], U05=1, U01=1)


def test_buying_back_one_lost_unit_takes_its_cash_and_gives_it_back(server):
    """BattleBasePopup.buyBack: TBuyBack(unit.code) after Player.buyBackItems([unit]) and addToInventory(unit.code)."""
    no_discount("U05")
    client, sid, _ = player_save(server, lambda user_object: user_object["userInfo"]["player"].update(cash=1000))
    before = stored(server, sid)

    batch(client, ("UserService.buyBack", [{"uic": "U05", "isSurvivalMode": None, "questId": None}]))

    after = stored(server, sid)
    assert player(after)["cash"] == 1000 - xml_cash("U05")
    assert player(after)["inventory"]["items"] == dict(player(before)["inventory"]["items"], U05=1)


def test_buying_back_with_nothing_lost_changes_nothing(server):
    client, sid, _ = player_save(server)
    before = stored(server, sid)

    batch(client, ("UserService.buyBack", [{"uic": None, "isSurvivalMode": False, "questId": None}]))

    after = stored(server, sid)
    assert player(after)["cash"] == player(before)["cash"]
    assert player(after)["inventory"] == player(before)["inventory"]


def test_a_revived_unit_is_paid_and_fights_again(server):
    """CombatBarUIItem.onClickShowRevivePopup: Player.reviveItems takes getModifiedCash(reviveUnitMultiplier) of the
    unit lost last (experiment empire_combat_revive_unit variant 4: 1.2), Fleet.reviveUnits puts it back with its full
    strength (Unit.<init>: getStrength) and TReviveUnits(fleet, [code]) goes to the server, which must pay the same
    and let the next resolveBattle see the unit alive: the player's attack names it, and the answer shows its strength
    (ps)."""
    import client_settings as rules
    codes = ["U05", "U01"]
    for code in codes:
        no_discount(code)
    client, sid = battle_save(server, codes, experiments={"empire_combat_revive_unit": 4})
    batch(client, ("WorldService.resolveBattle", [dict(BATTLE_PARAMS)]))  # the enemy kills one unit
    before = stored(server, sid)
    assert sorted(before["battle"][0]) == [0, 1]
    dead = list(before["battle"][0]).index(0)

    batch(client, ("WorldService.reviveUnits", [{"fleet": "fleet2_1", "units": [codes[dead]]}]))

    after = stored(server, sid)
    assert player(after)["cash"] == player(before)["cash"] - math.ceil(xml_cash(codes[dead]) * 1.2)
    assert list(after["battle"][0])[dead] == rules.strength(codes[dead])
    assert list(after["battle"][0])[1 - dead] == 1
    answer = batch(client, ("WorldService.resolveBattle", [dict(BATTLE_PARAMS, id=[dead, 0])]))[0]["data"]
    assert (answer["playerUnit"], answer["ps"]) == (dead, rules.strength(codes[dead]))


def test_buying_back_without_the_cash_changes_nothing(server):
    """BattleBasePopup checks Player.canBuyCash before buyBackItems: a buy-back the player cannot pay is not sent by
    the client, so the server neither takes cash below the price nor gives the unit."""
    no_discount("U05")
    client, sid, _ = player_save(server, lambda user_object: user_object["userInfo"]["player"].update(
        cash=xml_cash("U05") - 1))
    before = stored(server, sid)

    batch(client, ("UserService.buyBack", [{"uic": "U05", "isSurvivalMode": None, "questId": None}]))

    after = stored(server, sid)
    assert player(after)["cash"] == xml_cash("U05") - 1
    assert player(after)["inventory"] == player(before)["inventory"]


def test_a_revive_with_a_death_from_an_earlier_wave_does_not_fail(server):
    """Survival waves drop the dead from the battle's strength list; a death noted with an index of an earlier wave
    must not make reviveUnits fail (IndexError) or revive another unit."""
    client, sid = battle_save(server, ["U05"], experiments={"empire_combat_revive_unit": 4})
    with client.session_transaction() as save:
        save["battle_deaths"] = [[3, "U01", 100]]  # index 3 does not exist in a one-unit battle

    answers = batch(client, ("WorldService.reviveUnits", [{"fleet": "fleet2_1", "units": ["U01"]}]))

    assert answers[0]["errorType"] == 0
    assert stored(server, sid)["battle"][0] == [1]


# Survival Mode continue: GMBattle.continueSurvivalBattle(price) takes the price from player.cash (the price of the
# dialog, SurvivalModeManager.continuePurchaseCost: <gamesettings SurvivalModeContinueCost> split at "," and indexed by
# the variant of empire_survivalMode_continue_cost, DEFAULT_CONTINUE_COST 5 past its end), then
# SurvivalModeManager.loadSurvivalMode(..., continueGame true) sends SurvivalModeService.loadSurvivalMode.

def survival_continue_costs():
    return XML.find("gamesettings").get("SurvivalModeContinueCost").split(",")


def survival_save(server, cash, variant=None):
    def edit(user_object):
        user_object["userInfo"]["player"]["cash"] = cash
        if variant is not None:
            user_object["experiments"]["empire_survivalMode_continue_cost"] = variant

    client, sid, _ = player_save(server, edit)
    with client.session_transaction() as save:
        save["fleets"] = {"fleet1_%d" % zid(sid): ["UN33,780,0,0,0", "UN06,740,0,1,0"],  # get_last_fleet_name: the highest
                          "FleetName": {"name": "FleetName", "status": 4096, "playerLevel": 3, "units": ["U01,,,,"],
                                        "type": "army", "uid": 1, "target": "", "consumables": [], "inventory": [],
                                        "store": [0], "fleets": [], "invader": True}}
        save["last_battle"] = ([780, 740], [0, 0], [], None)
    return client, sid


def continue_request(**extra):
    return ("SurvivalModeService.loadSurvivalMode", [dict({"set": "", "eliteMode": False, "continueGame": True}, **extra)])


def test_continuing_a_survival_battle_takes_the_dialogs_price_in_cash(server):
    costs = survival_continue_costs()
    assert costs[0] == "5"  # no variant sent: index 0 of the XML list
    client, sid = survival_save(server, 100)

    answers = batch(client, continue_request())

    assert answers[0]["errorType"] == 0
    assert player(stored(server, sid))["cash"] == 100 - int(costs[0])


@pytest.mark.parametrize("variant", [3, 5, 8])
def test_the_survival_continue_price_follows_the_experiment_variant(server, variant):
    costs = survival_continue_costs()
    expected = int(costs[variant])
    assert expected != int(costs[0])
    client, sid = survival_save(server, 100, variant)

    batch(client, continue_request())

    assert player(stored(server, sid))["cash"] == 100 - expected


def test_a_survival_continue_variant_past_the_list_costs_the_clients_default(server):
    client, sid = survival_save(server, 100, len(survival_continue_costs()) + 2)

    batch(client, continue_request())

    assert player(stored(server, sid))["cash"] == 100 - 5  # SurvivalModeManager.DEFAULT_CONTINUE_COST


def test_starting_or_resuming_a_survival_battle_costs_nothing(server):
    client, sid = survival_save(server, 100)

    batch(client, ("SurvivalModeService.loadSurvivalMode", [{"set": "set3", "eliteMode": False}]))

    assert player(stored(server, sid))["cash"] == 100


# Battle powers: Fleet.addConsumable -> Fleet.spendConsumable (PlayerMana.allow first, then Fleet.useConsumable, which
# takes one from player.inventory unless the power is secondary, then PlayerMana.spend(item.mana)) and only then
# TAssignConsumable -> WorldService.assignConsumable. A power of the game data has energy 0. (The server already did
# this before: quest_engine.progress_useGeneral_consumable; these tests keep it.)

def power_xml(code):
    return ITEMS[code].find("consumable")


def power_battle_save(server, inventory_items, mana=100):
    def edit(user_object):
        user_object["userInfo"]["player"]["inventory"]["items"].update(inventory_items)
        user_object["userInfo"]["player"]["mana"] = {"value": mana}
        user_object["userInfo"]["world"]["research"] = {}

    client, sid, _ = player_save(server, edit)
    with client.session_transaction() as save:
        save["fleets"] = {"fleet2_1": ["U05,,,,"], "fleet3_1": [{"-U01": "1"}, {"-U05": "1"}]}
    return client, sid


def assign_power(code, unit=1):
    return ("WorldService.assignConsumable",
            [{"id": unit, "level": 0, "name": "fleet3_1", "fleet": None, "map": None, "code": code}])


def test_using_a_power_takes_one_from_the_inventory(server):
    assert power_xml("N04").get("secondary") is None and power_xml("N04").get("mana") is None
    client, sid = power_battle_save(server, {"N04": 3})

    answers = batch(client, assign_power("N04"))

    assert answers[0]["errorType"] == 0
    after = stored(server, sid)
    assert inventory(after["user_object"])["N04"] == 3 - 1
    assert player(after)["mana"]["value"] == 100


def test_the_last_power_of_a_code_leaves_a_zero_like_the_client(server):
    client, sid = power_battle_save(server, {"N04": 1})

    batch(client, assign_power("N04"))

    assert inventory(stored(server, sid)["user_object"])["N04"] == 0  # Player.removeInventoryItem: count - 1


def test_a_secondary_power_takes_mana_and_nothing_from_the_inventory(server):
    code = "N61"
    xml = power_xml(code)
    assert xml.get("secondary") == "1" and xml.get("mana") == "5"
    client, sid = power_battle_save(server, {code: 2}, mana=12)

    answers = batch(client, assign_power(code))

    assert answers[0]["errorType"] == 0
    after = stored(server, sid)
    assert player(after)["mana"]["value"] == 12 - int(xml.get("mana"))
    assert inventory(after["user_object"])[code] == 2  # useConsumable: secondary returns true before the inventory


def black_market_part(item_code, part_code):
    item = next(i for i in XML.find("blackmarketItems").findall("item") if i.get("code") == item_code)
    return next(p for p in item.findall("part") if p.get("code") == part_code)


def black_market_cost(part, rare_type):
    """BlackMarketTradeSlot.removeParts, from the XML: scrap -> inventory SC01; nrareN -> the resource at index
    firstRare + (N + rareResourceType - firstRare) % 5 (WorldResourceManager.rareResourceIndex, first rare index 3,
    5 rares), types of <resources>; any other type is the resource itself. Returns (scrap, {resource: count})."""
    types = xml_resource_types()
    scrap, spent = 0, {}
    for require in part.findall("require"):
        count = int(require.get("count"))
        if require.get("type") == "scrap":
            scrap += count
        elif require.get("type").startswith("nrare"):
            index = 3 + (int(require.get("type")[5:]) + rare_type - 3) % 5
            spent[types[index]] = spent.get(types[index], 0) + count
        else:
            spent[require.get("type")] = spent.get(require.get("type"), 0) + count
    return scrap, spent


@pytest.mark.parametrize("item_code, part_code, rare_type", [("DE20", "B330", 3), ("BB23", "B564", 3),
                                                              ("BB23", "B564", 6), ("N42", "B69", 5)])
def test_a_black_market_trade_takes_the_scrap_and_resources_and_stocks_the_part(server, item_code, part_code,
                                                                                rare_type):
    """BlackMarketTradeSlot.onTradeClicked: removeParts() (scrap SC01 from the inventory, the rest as
    updateResourceAmount(type, -count)), then addToInventory(part code) (count 1), then TBlackMarketTradePart(
    itemCode, partCode) -> BlackMarketHelperService.tradeForPart [itemCode, partCode]."""
    scrap, spent = black_market_cost(black_market_part(item_code, part_code), rare_type)
    assert scrap > 0 and spent

    def edit(user_object):
        user_object["userInfo"]["player"]["playerResourceType"] = rare_type
        user_object["userInfo"]["world"]["resources"].update({name: 10_000 for name in xml_resource_types().values()})
        user_object["userInfo"]["player"]["inventory"]["items"].update({"SC01": scrap + 3, part_code: 2})

    client, sid, _ = player_save(server, edit)
    before = resources(stored(server, sid))

    batch(client, ("BlackMarketHelperService.tradeForPart", [item_code, part_code]))

    after = stored(server, sid)
    assert inventory(after["user_object"])["SC01"] == 3
    assert inventory(after["user_object"])[part_code] == 3
    for name in xml_resource_types().values():
        assert resources(after)[name] == before[name] - spent.get(name, 0), name


def test_a_black_market_trade_without_all_the_requirements_changes_nothing(server):
    """The client trades only when it has every requirement (checkHasAllItems); a call without them (one scrap short)
    must not take anything or give the part."""
    scrap, _ = black_market_cost(black_market_part("DE20", "B330"), 3)

    def edit(user_object):
        user_object["userInfo"]["world"]["resources"].update({name: 10_000 for name in xml_resource_types().values()})
        user_object["userInfo"]["player"]["inventory"]["items"].update({"SC01": scrap - 1})

    client, sid, _ = player_save(server, edit)
    before = stored(server, sid)

    batch(client, ("BlackMarketHelperService.tradeForPart", ["DE20", "B330"]))

    after = stored(server, sid)
    assert inventory(after["user_object"]) == inventory(before["user_object"])
    assert resources(after) == resources(before)


@pytest.mark.parametrize("count", [1, 4])
def test_reviving_allies_charges_the_clients_cash_per_ally(server, count):
    """ReviveAlliesManager.reviveAllies: cash -= revived * m_reviveCostPerAlly, the gameSettings reviveCostPerAlly
    attribute read with getInt default 2 (ReviveAlliesManager.<init>, pushbyte 2); the client sends
    TReviveAllies(reviveCount) = PVPService.reviveAllies [count]."""
    assert XML.find("gamesettings").get("reviveCostPerAlly") is None
    client, sid, _ = player_save(server, lambda user_object: user_object["userInfo"]["player"].update(cash=50))

    batch(client, ("PVPService.reviveAllies", [count]))

    assert player(stored(server, sid))["cash"] == 50 - 2 * count
