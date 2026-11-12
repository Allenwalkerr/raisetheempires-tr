"""Unit Warehouses / depots (WHS1 "Warehouse Air 01", WHN1 "Warehouse Navy 01", WHA1 "Warehouse Army 01").

Everything here is off unless the server runs with --warehouses (init_settings.warehouses). With the flag off a login,
a setState and the performAction steps "add" and "placeFromWarehouse" are exactly what they were without this module
(tested): nothing below runs, and "add" stays the market step.

What the client does (ZGame.109338.swf, read with turkce/araclar/abc.py; the server only stores what the client did):

The three items (XML): type building / subtype military, buyable, requiredLevel 23, cost coins 50000 + wood 5000 +
rare 50, <requiredExperiment name="empire_depot_{air,navy,army}_master" variants="3">, warehouseType air / navy /
army, <warehouseTiers> (11 capacities) and <warehouseUpgrades> (10 consumables XAD*, XND*, XMD*, each a list of
parts). WarehouseExperimentManager.initExperimentVars is an empty stub; registerWarehouse (called by
WarehouseComponent.onAdd, offsets 90-101) sets m_masterOn = true, and warehouseExperimentOnForType(air|navy|army)
returns m_masterOn. So the client turns the feature on by itself as soon as one warehouse exists; the experiment above
is only what shows the item in the store (and starts the quests Q120J/K/L). The server gives it at login.

What a warehouse stores (the world object of the warehouse, read at load):
- BuildingEntity.createComponentsFromList (offsets 281-310) makes a WarehouseComponent for every item whose
  <components> has it; WarehouseComponent.<init> (offsets 35-232) reads the world object (EntityInit.m_object, the
  object the server saved): "limit" (int, 0 if missing), "tier" (int, 1 if missing) and "items" (an object
  {unitCode: count}, for each key modifyUnits(code, count) = WarehouseUnitManager.modifyUnits too), then
  updateLimitByTier OVERWRITES m_limit with getCapacityAtTier(tier) = warehouseTiersAsArray[tier - 1]. So "limit" is
  read and thrown away; tier and items are what count. The count of all units (m_itemCount) is the sum of the items;
  atLimit is m_itemCount >= m_limit; numTiers = number of <tier>; atMaxTier = tier >= numTiers.
- The server writes exactly those fields on the warehouse object: "items" {code: n} (no key at 0), "tier", and "limit"
  (equal to the capacity of the tier, for the human reading the save).

Putting a unit in (TWarehouseAdd, performAction step "add"):
- GMObjectMove.doHandleClick (offsets 523-724): a unit dropped on a warehouse whose WarehouseHoverManager cache says
  validWarehousePlacement dispatches WarehouseComponent.EVENT_WAREHOUSE_ADD {item: the unit's entity, itemCode, source:
  m_source} on the warehouse, then removeFromSource and GMSell.clearObject(entity, true), which removes the unit's map
  object locally and sends NO sell / clear (GMSell.sellOrClearObject: the second boolean skips the transaction).
- WarehouseHoverManager.update: valid = the warehouse's warehouseType equals the unit's subType and the item
  GameItem.isUnit (type Buildable, subtype army / navy / air); objectValidForStorage: the unit's WorldUnitComponent type
  must be UNIT_AVAILABLE (0, not in a fleet or a market); WarehouseComponent.acceptsUnits: the state is built
  (BehaviorStateMachine.isCurrentStateBuilt: state >= builtState); the warehouse is not atLimit unless it is the unit's
  own source (id == sourceId).
- WarehouseDialogState.onItemAdded (offsets 0-172): GMObjectPlace.placeItem(item, source), then
  TWarehouseAdd(warehouse, unit entity, itemCode, source). placeItem: SOURCE_INVENTORY (2) = Player.removeInventoryItem,
  SOURCE_STORE (1) = Player.buyItem(item, cash != 0), anything else nothing. TWarehouseAdd.<init>: m_params =
  {item: itemCode, itemid: the entity's GameDataComponent id, facid: WarehouseHoverManager.sourceId, source (only if
  > SOURCE_NONE = 0)}; perform: signedWorldAction("add", m_params). TWorldState.signedWorldAction is
  signedWorldAction(step, ...rest) and sends [step, the warehouse's save object, [m_params]]: the same shape as the
  market's "add" (TMarketAdd), whose third parameter the server already reads as a list of one object.
- So itemid is the island unit's object id when the unit was on the island (source 0); 0 for a unit that has no id yet
  (bought in the store, taken from the inventory or collected from a building: its entity was never given one, ids
  come from GameDataComponent.setIDFromWorld = IslandWorld.getUniqueID = ++m_globalId at PURCHASED); facid is -1
  (m_sourceId = pushbyte 255) unless the unit comes out of a building (SimpleClickBuildingState.handleClick sets it to
  the building, source SOURCE_BUILDING 3) or out of another warehouse (GMWarehouseObjectPlace.<init> sets it to that
  warehouse; GMWarehouseObjectPlace.removeFromSource then WarehouseComponent.remove(code) = modifyUnits(code, -1)).
- A unit collected from a barracks / hangar / drydock (makesDepotStorableItems="true" in the XML) goes straight into the
  warehouse: SimpleClickBuildingState.shouldSendSetStateTransaction answers false while the hover cache is a valid
  warehouse placement, so the collect click sends NO setState; onItemAdded then dispatches OBJECT_PLACED_CLIENT, which
  makes the building continue its state transition locally (onObjectPlaced -> continueStateTransition -> clicked). The
  server has to make that transition itself (click_next_state, as setState would, referenceItem cleared as in the
  setState step). A unit built in the LE unit factory (LEUnitFactoryManager.startBuildPlacement, source
  SOURCE_BUILDING, facid = the factory) goes the same way and onUnitPlaceSuccess -> deductParts takes the parts
  (le_factory.factory_build does that for "place").

Taking a unit out (TUnitPlaceFromWarehouse, performAction step "placeFromWarehouse"):
- WarehouseUnitScreen.onSlotSelected starts GMWarehouseObjectPlace(unit code, warehouse). Its onMouseUp (offsets
  229-234) dispatches EVENT_WAREHOUSE_REMOVE {warehouseId: the warehouse's id, entity: the new unit entity} after the
  placement; WarehouseComponent.onItemRemoved does modifyUnits(code, -1) and WarehouseDialogState.onItemRemoved sends
  TUnitPlaceFromWarehouse(entity, warehouseId): m_params = {warehouseIdNum}; perform: signedWorldAction(
  "placeFromWarehouse", m_params), so [step, the NEW unit's save object, [{warehouseIdNum}]]. The save object is built
  by TWorldState.<init> (GameDataComponent.getSaveObject) before the id is set, so its id is 0: the server gives the
  unit the next object id, ++world.globalObjectId, exactly as the "place" step does and as the client's own
  getUniqueID counter does a moment later. Its itemName is the unit's name, its position "x,y,direction".
  TUnitPlaceFromWarehouse.onComplete only dispatches OBJECT_PLACED. No cost, nothing from the inventory.

Upgrading (tiers):
- WarehouseUnitScreen.getMoreButtonClick (offsets 34-105): the consumable to gather is
  warehouseUpgradesAsArray[min(tier - 1, count - 1)]; WarehouseUpgradePartsGather is a PartsGather: onFinishClick
  removes requiredCount of each of the first four parts from the inventory (Player.removeInventoryItem), the counts
  are PartsBuildingItem.getPartCountForIndex (countv1..countv5 by the experiment empire_depot_*_parts, as
  parts_building.part_count), completePartsItem dispatches EVENT_WAREHOUSE_UPGRADE {upgradeItem}.
  WarehouseComponent.onUpgraded: tier++ (only below numTiers) and the limit follows the tier.
  WarehouseDialogState.onUpgraded: stateMachine.storeReferenceData(upgradeItem.name) and clickNextState, which sends
  setState with referenceItem = the upgrade item's CODE (DialogState.getSetStateReferenceItemName) from state 14
  (WarehouseDialog, clickNext 15, "upgrading", autoNext 14 with duration 0). The server does the upgrade when that
  setState comes (before_set_state): the item is the expected one for the tier, the warehouse is built and below its
  last tier: tier + 1, parts out of the inventory as far as they are there.
- Selling: GMSell.canSellHighlightedObject refuses a warehouse with units in it (totalItemCount != 0), so no sell of a
  full warehouse reaches the server.

Fleets (the client's own code; the server changes nothing in battles or fleets):
- Fleet.modifyUnitInventory (add branch): Player.removeInventoryItem, else WorldUnitManager.holdUnit(code,
  UNIT_IN_FLEET) (the island unit, source FLEET_UNIT_IN_WORLD 0), else WarehouseUnitManager.holdUnit(code, false) (source
  FLEET_UNIT_IN_WAREHOUSE 2). WarehouseUnitManager.holdUnit only counts a held number per code (m_heldUnits);
  getNumAvailable = all - held. The units of a warehouse stay in its "items" while a fleet holds them.
- Fleet.<init> (offsets 586-666): for each unit of a fleet it reads store[i] as the unit's source and, for source 2,
  holdUnit(code, true) again. This server never gives the client a fleet at login (world.fleets is [], the
  WorldService.addFleet answer is only kept for the battle code in session["fleets"]), so after a reload nothing is
  held and nothing is double: the warehouse holds its items, the island its units.
- Losses: Battle.killUnit -> Fleet.removeUnitObject -> WarehouseUnitManager.remove -> WarehouseComponent.remove
  (modifyUnits(code, -1)) is local; no performAction step follows, and this server does not record the loss of island
  units either (nothing removes a dead world unit). So a unit of a warehouse that dies in a battle is back after F5,
  like an island unit is. Not changed here (it is the existing rule for all units).

Quests: Q120J / Q120K / Q120L (level 23, experiments above, autoComplete) give WHS1 / WHN1 / WHA1 and start QB124 ...
QB136, whose tasks countUnitsPlacedInDepot (item = the depot code, total) and countDepotsUpgraded (item, total,
warehouseMinTier) are not known to the client (no such string in the swf: the progress is computed by the server).
NOT VERIFIED in the client, read from the names only: countUnitsPlacedInDepot = the number of units stored in the
warehouses of that item; countDepotsUpgraded = the number of warehouses of that item with tier >= warehouseMinTier.

Not verified / not done: that every path above behaves the same in the running game (nothing was tried in it);
the warehouse sell guard on the server (the client refuses it); the unit loss in a battle (above).
"""
from flask import session

import init_settings as settings
import le_factory
import parts_building
import quest_engine
from game_settings import lookup_item_by_code, lookup_item_by_name, lookup_state_machine, simple_list
from quest_engine import handle_quest_progress, new_quest_with_sequels
from state_machine import click_next_state, do_costs

EXPERIMENTS = {"empire_depot_air_master": 3, "empire_depot_navy_master": 3, "empire_depot_army_master": 3}
STEPS = ("add", "placeFromWarehouse")
STEP_ADD = "add"
STEP_PLACE = "placeFromWarehouse"
# MarketEvent.<cinit>
SOURCE_NONE, SOURCE_STORE, SOURCE_INVENTORY, SOURCE_BUILDING = 0, 1, 2, 3
UNIT_SUBTYPES = ("army", "navy", "air")  # UnitItem.ARMY / NAVY / AIR (GameItem.isUnit)
UNIT_AVAILABLE = 0  # WorldUnitManager.UNIT_AVAILABLE; the server stores a held unit as data.unit
GIFT_QUESTS = {"Q120J": 23, "Q120K": 23, "Q120L": 23}  # the quests that give WHS1, WHN1, WHA1, and their level
TASK_UNITS = "countUnitsPlacedInDepot"
TASK_UPGRADED = "countDepotsUpgraded"
LE_FACTORY = "LEF1"

# the three gift quests are started by this module only (like defense_tower.GIFT_QUESTS). Also with the flag off: a
# save that holds the depot experiments gets no warehouse it could not use (the steps need the flag)
quest_engine.gated_quests.update(GIFT_QUESTS)


def _user():
    return session['user_object']


def _objects():
    return _user()["userInfo"]["world"]["objects"]


def _find(object_id):
    return next((o for o in _objects() if str(o.get("id")) == str(object_id)), None)


def _int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _item_of(world_object):
    try:
        return lookup_item_by_name(world_object["itemName"])
    except (KeyError, ValueError, TypeError):
        return None


def warehouse_item(world_object):
    """The GameItem of a world object if it is a warehouse (GameItem.warehouseType != ''), else None."""
    item = _item_of(world_object) if world_object else None
    return item if item and item.get("-warehouseType") else None


def _first(params):
    """The m_params object of a performAction step: the third parameter is the rest array [m_params]."""
    if isinstance(params, (list, tuple)):
        params = params[0] if params else {}
    return params if isinstance(params, dict) else {}


def handles(step, params):
    """Whether this performAction call is a warehouse call: placeFromWarehouse always, "add" when its target (the
    save object the client sends as the second parameter) is a warehouse. The market's "add" is not."""
    if not settings.warehouses or step not in STEPS:
        return False
    if step == STEP_PLACE:
        return True
    target = params[1]
    if warehouse_item(_find(getattr(target, "id", None))):
        return True
    try:
        return bool(lookup_item_by_name(getattr(target, "itemName", None)).get("-warehouseType"))
    except ValueError:
        return False


def tiers(item):
    """GameItem.warehouseTiersAsArray: the capacity of each tier."""
    return [int(t) for t in simple_list(item["warehouseTiers"]["tier"])]


def tier_of(world_object):
    """WarehouseComponent.<init>: tier is 1 when the object has none."""
    value = world_object.get("tier")
    return 1 if value is None else _int(value)


def capacity(item, tier):
    """WarehouseComponent.getCapacityAtTier: warehouseTiersAsArray[tier - 1] (nothing = 0 outside the array)."""
    capacities = tiers(item)
    return capacities[tier - 1] if 0 <= tier - 1 < len(capacities) else 0


def stored(world_object):
    items = world_object.get("items")
    return items if isinstance(items, dict) else {}


def total(world_object):
    """WarehouseComponent.totalItemCount: the units in the warehouse."""
    return sum(_int(n) for n in stored(world_object).values())


def is_built(world_object, item):
    """BehaviorStateMachine.isCurrentStateBuilt: state >= builtState."""
    machine = lookup_state_machine(item['stateMachineValues']['-stateMachineName'],
                                   item['stateMachineValues'].get('define', []), None)
    return _int(world_object.get("state")) >= _int(machine["-builtState"])


def _write(world_object, item, items, tier):
    world_object["items"] = {code: n for code, n in items.items() if n > 0}
    world_object["tier"] = tier
    world_object["limit"] = capacity(item, tier)


def add_unit(world_object, item, code, count=1):
    items = dict(stored(world_object))
    items[code] = _int(items.get(code)) + count
    _write(world_object, item, items, tier_of(world_object))


def remove_unit(world_object, item, code):
    """WarehouseComponent.modifyUnits(code, -1): only if the warehouse has one. Returns whether it did."""
    items = dict(stored(world_object))
    if _int(items.get(code)) < 1:
        return False
    items[code] -= 1
    _write(world_object, item, items, tier_of(world_object))
    return True


def unit_item(code):
    """The GameItem of a unit code (GameItem.isUnit), else None."""
    try:
        item = lookup_item_by_code(code)
    except (ValueError, KeyError, TypeError):
        return None
    return item if item.get("-type") == "Buildable" and item.get("-subtype") in UNIT_SUBTYPES else None


def _fits(warehouse, item, unit):
    """WarehouseHoverManager.update: the warehouse's type is the unit's subtype."""
    return unit is not None and item.get("-warehouseType") == unit.get("-subtype")


def _response(object_id, meta):
    return {"errorType": 0, "userId": 1, "metadata": meta, "data": {"id": object_id}}


def _free_island_unit(object_id, code):
    """The unit of the island the client has just taken off the map (WarehouseHoverManager.objectValidForStorage:
    only UNIT_AVAILABLE ones), else None."""
    unit = _find(object_id) if object_id else None
    item = _item_of(unit) if unit else None
    data = unit.get("data") if unit else None
    if item is None or item.get("-code") != code or (isinstance(data, dict) and data.get("unit")):
        return None
    return unit


def _take_from_source(source, facid, itemid, code, unit, meta):
    """What the client did to the place the unit came from. Returns False when the source cannot give it."""
    player = _user()["userInfo"]["player"]
    if source == SOURCE_INVENTORY:  # GMObjectPlace.placeItem: Player.removeInventoryItem
        items = player["inventory"]["items"]
        if items.get(code, 0) < 1:
            return False
        items[code] -= 1
        if items[code] <= 0:
            del items[code]
    elif source == SOURCE_STORE:  # Player.buyItem: the cash of a unit (as the "place" step charges it)
        costs = unit.get("cost") or {}
        do_costs({k: v for k, v in costs.items() if k == "-cash"})
    elif source == SOURCE_BUILDING:
        building = _find(facid)
        building_item = _item_of(building) if building else None
        if building_item is None:
            return False
        if building_item.get("-code") == LE_FACTORY:
            if not le_factory.factory_build(unit["-name"]):  # the factory takes the parts, else there is no unit
                return False
        elif building_item.get("-makesDepotStorableItems") == "true":
            if building.get("referenceItem") not in (code, unit.get("-name")):  # the unit it has made, ready
                return False
            # the collect click, whose setState the client did not send (see the docstring)
            click_next_state(True, building["id"], meta, "setState", None, cancel=None)
            building["referenceItem"] = None
        else:
            return False
    else:
        origin = _find(facid) if facid is not None and facid >= 0 else None
        origin_item = warehouse_item(origin)
        if origin_item is not None:  # out of another warehouse (removeFromSource)
            return remove_unit(origin, origin_item, code)
        island = _free_island_unit(itemid, code)
        if island is None:
            return False
        _objects().remove(island)
    return True


def progress_units_in_depots():
    """countUnitsPlacedInDepot (not verified in the client, see the docstring)."""
    def progress(task, progress, i, extra, *args):
        if task["_action"] != TASK_UNITS or progress >= int(task["_total"]):
            return False
        names = {lookup_item_by_code(task["_item"])["-name"]}
        count = min(sum(total(o) for o in _objects() if o.get("itemName") in names), int(task["_total"]))
        extra["total"] = count
        return count != progress
    return progress


def progress_depots_upgraded():
    """countDepotsUpgraded (not verified in the client, see the docstring)."""
    def progress(task, progress, i, extra, *args):
        if task["_action"] != TASK_UPGRADED or progress >= int(task["_total"]):
            return False
        names = {lookup_item_by_code(task["_item"])["-name"]}
        count = min(sum(1 for o in _objects() if o.get("itemName") in names
                        and tier_of(o) >= int(task.get("_warehouseMinTier", 1))), int(task["_total"]))
        extra["total"] = count
        return count != progress
    return progress


def _quest_progress(meta):
    handle_quest_progress(meta, lambda *args: progress_units_in_depots()(*args) or progress_depots_upgraded()(*args))


def update_warehouses(user, new_quests, meta):
    """On login: the experiments, the quests that give the warehouses (by level), the depots' quest tasks."""
    if not settings.warehouses:
        return
    user.setdefault("experiments", {}).update(EXPERIMENTS)
    level = user["userInfo"]["player"].get("level", 0)
    for name, required in GIFT_QUESTS.items():
        if level >= required:
            new_quest_with_sequels(name, new_quests, meta, force=True)
    _quest_progress(meta)


def add_response(target, params, meta):
    """performAction "add" on a warehouse (TWarehouseAdd)."""
    object_id = getattr(target, "id", None)
    response = _response(object_id, meta)
    warehouse = _find(object_id)
    item = warehouse_item(warehouse)
    p = _first(params)
    code = p.get("item")
    unit = unit_item(code)
    if item is None or not is_built(warehouse, item) or not _fits(warehouse, item, unit):
        print("Ignoring warehouse add for", object_id, ": not a built warehouse for", code)
        return response
    source = _int(p.get("source"), SOURCE_NONE)
    facid = _int(p.get("facid"), -1)
    if total(warehouse) >= capacity(item, tier_of(warehouse)):  # WarehouseComponent.atLimit
        print("Ignoring warehouse add for", object_id, ": full")
        return response
    if not _take_from_source(source, facid, _int(p.get("itemid")), code, unit, meta):
        print("Ignoring warehouse add of", code, ": nothing to take it from")
        return response
    add_unit(warehouse, item, code)
    print("Warehouse", object_id, "now holds", warehouse["items"])
    _quest_progress(meta)
    return response


def place_response(target, params, meta):
    """performAction "placeFromWarehouse" (TUnitPlaceFromWarehouse): target is the NEW unit's save object."""
    p = _first(params)
    warehouse = _find(p.get("warehouseIdNum"))
    item = warehouse_item(warehouse)
    try:
        unit = lookup_item_by_name(getattr(target, "itemName", None))
    except ValueError:
        unit = None
    code = unit.get("-code") if unit else None
    if item is None or not is_built(warehouse, item) or not _fits(warehouse, item, unit_item(code)) \
            or _int(stored(warehouse).get(code)) < 1:
        print("Ignoring placeFromWarehouse from", p.get("warehouseIdNum"), ":", code, "is not there")
        return _response(getattr(target, "id", None), meta)
    remove_unit(warehouse, item, code)
    world = _user()["userInfo"]["world"]
    world["globalObjectId"] += 1  # IslandWorld.getUniqueID, as for "place"
    object_id = world["globalObjectId"]
    _objects().append({"id": object_id, "itemName": unit["-name"], "position": getattr(target, "position", None),
                       "referenceItem": None, "state": 0})
    click_next_state(True, object_id, meta, STEP_PLACE, None)
    print("Warehouse", warehouse["id"], "gave", code, "as object", object_id)
    _quest_progress(meta)
    return _response(object_id, meta)


def action_response(step, target, params, meta):
    """The performAction steps of the warehouses; target is the second parameter (the save object of the entity)."""
    return add_response(target, params, meta) if step == STEP_ADD else place_response(target, params, meta)


def before_set_state(object_id, reference_item, meta):
    """setState on a warehouse with an upgrade as the reference item: the tier goes up (see the docstring)."""
    if not settings.warehouses or not reference_item:
        return
    warehouse = _find(object_id)
    item = warehouse_item(warehouse)
    if item is None or not is_built(warehouse, item):
        return
    tier = tier_of(warehouse)
    upgrades = simple_list(item["warehouseUpgrades"]["upgrade"])
    if tier >= len(tiers(item)) or reference_item != upgrades[min(tier - 1, len(upgrades) - 1)]:
        return
    upgrade = lookup_item_by_code(reference_item)
    items = _user()["userInfo"]["player"]["inventory"]["items"]
    for part in simple_list(upgrade.get("part", []))[:parts_building.NUM_SLOTS]:
        count = parts_building.part_count(upgrade, part)
        if items.get(part["-code"]) and items[part["-code"]] >= count:
            items[part["-code"]] -= count
    _write(warehouse, item, dict(stored(warehouse)), tier + 1)
    print("Warehouse", object_id, "upgraded to tier", tier + 1)
    _quest_progress(meta)
