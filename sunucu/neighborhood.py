"""Neighborhood (BB24, with the part stages BB25 and BB26): houses are moved into the building, three blocks of
five slots, harvested together, with a coin bonus for a full block.

Everything here is off unless the server runs with --neighborhood (init_settings.neighborhood). With the flag off a
login and the four steps behave as without this module (tested).

What the client does (ZGame.109338.swf; the server only stores what the client did):
- BB24 "Neighborhood" is a normal buildable (cost 75000 coins, level 18, limit 1, requiredExperiment
  empire_neighborhood_master == 3, ExperimentsManager.validateItem). Quests QNBHD0 (hidden, autoComplete, level 18,
  the same experiment, rewards BB24) -> QNBHD1 (place it, reach state 20) -> QNBHD2 (neighborhoodHouses 4,
  blockUnlocked 1) -> QNBHD3 (state 21 or 22, reward 5 xk01). The two QNBHD2 tasks are not known to the client (no such
  string in the swf), the server computes them: neighborhoodHouses = houses inside the building (its text: "Add Houses
  to the Neighborhood"), blockUnlocked = the 5th slot of block 1 ("Unlock slot 5 in the first Neighborhood Block", hint
  "You'll need to staff your Neighborhood to unlock the 5th slot"). Not verified in the client, read from the texts.
- NeighborhoodStateMachine: states 1..18 build it, 19 shows Speech_Neighborhood_02, 20/21/22 ("stage1/2/3", className
  NeighborhoodDialog, attribute blocks 1/2/3) are the finished building. NeighborhoodHelper.NEIGHBORHOOD_BUILD_STATE
  is 20. A click on the building in 20..22 opens PU_Neighborhood.swf (NeighborhoodDialogState.showDialog ->
  NeighborhoodDialog.display, only at home); the dialog's m_blocks is the state's blocks, so a stage opens that many
  blocks. The tabs of the other blocks have an "Unlock" button (onUnlock -> NeighborhoodDialogState.showPartDialog:
  BuildingPartsGather for the item of the state's partsFrom, BB25 in state 20, BB26 in 21); its FINISHED event
  is onFinished -> clickNextState, which reaches the server as a setState (parts_building.remove_parts takes the
  parts, as the client's PartsGather.onFinishClick does).
- The world object carries blocks {block1: [house, ...], block2: [...], block3: [...]} (NeighborhoodDialogState.enter
  adds the workers and workersCap of every house in it to the population, NeighborhoodHelper.isNeighborhoodEmpty
  reads the blocks; GMSell.doHandleClick refuses to sell a Neighborhood that is not empty).
- Four transactions, each performAction [step, the building's save object, [args]] (signedWorldAction takes
  ...rest, so the third parameter is always a list):
  * NeighborhoodInfo (TGetNeighborhoodInfo.perform): [{id}]. onComplete hands the answer's data to
    NeighborhoodDialog.setupUI, which keeps it as m_result and also sets the building's userData to it: the answer is
    the whole world object (itemName and state are read again by NeighborhoodHelper.resetTimer), plus blocks,
    harvest_info, crewInfo and slot_unlocked.
  * addItem (TNeighborhoodAdd.perform): [house save object, {block}]. GMNeighborhoodAdd.doHandleClick sends it for a
    clicked house (type building, subtype residential, BuildingFSMComponent.isBuilt, PVP rules), then removes the house
    from the island (WorldObjectManager.removeObject, entity.destroy): the house is only inside the building. No coins,
    no energy.
  * removeItem (TNeighborhoodRemove.perform): [house save object with the new position, {block}]. The house is put
    back on the island by GMNeighborhoodRemove (GMObjectPlace with m_object = the house of the block: same id, state and
    position are read from it, GameDataComponent.<init>, BuildingEntity.createEntity). Because m_object.neighborhood is
    set GMObjectPlace.onMouseUp sends no TDecorationPlace and charges nothing.
  * harvest (THarvestNeighborhood.perform): [[house ids]]. NeighborhoodDialog.onHarvestFinal: for every house of the
    blocks whose harvest_info entry has duration == -1 it adds the id and rewards int(coins), int(xp) and
    updateResourceAmount("energy", int(energy)) (RewardPickup.init calls doReward at once, so the coins are in the
    player's coins right away). Before that it needs checkResourceAmount("energy", sum of the energies) (energy plus a
    negative sum not below 0), otherwise BuyEnergyPopup. For a block with NUM_SLOTS (5) houses it adds
    int(bonusInfo[block - 1] * the coins that block gave / 100) with bonusInfo 5, 7, 10 (the texts say the same:
    "5% Coin bonus in Block 1" ...).
- Block slots (NeighborhoodDialog.setupUI): four cards, and a fifth one in blocks 2 and 3 always, in block 1 only if the
  answer's slot_unlocked is true; otherwise block 1 shows the "locked" card with the crew (NUM_CREW = 3, text "{have}/
  {need} positions filled", crewInfo.length). The crew can be asked from friends (RequestCrewDialog) or each place
  bought for CREW_COST = 3 cash (CrewManager.buyCrewSlot, TStaffPosition); the XML's crewCostTemplate neighborhood
  slotcost is 3 too. Our rule slot_unlocked = crewInfo has NUM_CREW entries is read from those texts; the client never
  computes it (the real server did). Not verified.
- The client reads per house: harvest_info[id] = {id, coins, xp, energy, duration, lastUpdated}. populateCard shows the
  coins and the harvest mark when duration == -1; getRemainingTime uses parseTimeAsSeconds(duration) and
  lastUpdated (ms) to time the "coins ready" icon of the building. The values are the server's: here the ones of the
  house's own state machine, computed like click_next_state does: the house is "ready" in a state that has
  multiharvestable (DefaultHouseStateMachine state 9), harvesting goes through its clickNext state (10: coins from
  $CollectingTaxesCoins, energy -1, xp $WorkersSpawnedXP default 1) and on to the maturing state 8 with
  lastUpdated = now, as a click on the house does.

Not done / not verified:
- PU_NeighborhoodParts.swf (the parts window of the Unlock buttons: BuildingPartsGather.assetUrl = dialogs/ + the
  item's buildingPartsDialog, BB25/BB26) is not in the assets. empires-server.py ASSET_STAND_INS serves
  WeaponCenter_PartsGather.swf for it, another building's art. Evidence: PartsGather.onLoadComplete builds the window
  from the swf's class "PartsDialog" and reads buyAll_bt, back_bt, slots_mc.card_mc_1..4 and (updateElements /
  updateSlots / BuildingPartsGather.set*Text) exit_bt, title_tf, description_tf, instructions_tf, percent_tf,
  itemName_tf, count_tf, icon, bigIcon, ask_bt, buy_bt, checklistIcon_mc, cashIcon_mc, empirePoints_mc, discount_mc,
  unitCard_mc, upgrades_mc; hint_tf is optional (setHintText tests it first). That swf contains all of those names
  (scanned in the decompressed swf; many other parts dialogs do too). Names are checked, not how the clip looks or behaves. Not tried
  in the game.
- The cap of the coin storage in PlayerResources.cap (the client's bonus is the real change of the coins).
- The quest tasks' meaning (above), slot_unlocked (above). Nothing was tried in the game.
"""
import copy
import time

from flask import session

import init_settings as settings
from game_settings import game_settings, lookup_item_by_name, lookup_raw_state_machine, lookup_state_machine, \
    simple_list
from quest_engine import handle_quest_progress, new_quest_with_sequels
from state_machine import do_state_rewards, parse_duration

EXPERIMENTS = {"empire_neighborhood_master": 3}  # requiredExperiment and activateExperimentNeeded of BB24 and QNBHD*
ITEM = "Neighborhood"  # BB24
MACHINE = "NeighborhoodStateMachine"
BUILD_STATE = 20  # NeighborhoodHelper.NEIGHBORHOOD_BUILD_STATE
NUM_BLOCKS = 3  # NeighborhoodDialog.NUM_BLOCKS
NUM_SLOTS = 5  # NeighborhoodDialog.NUM_SLOTS
NUM_CREW = 3  # NeighborhoodDialog.NUM_CREW
BONUS = (5, 7, 10)  # NeighborhoodDialog.<init>: bonusInfo
READY = -1  # harvest_info[id].duration of a house that can be harvested
MIN_LEVEL = 18  # <requires type="level" count="18"/> of QNBHD*, <requiredLevel> of BB24
GIFT_QUEST = "QNBHD0"
STEPS = ("NeighborhoodInfo", "addItem", "removeItem", "harvest")
TASK_HOUSES = "neighborhoodHouses"
TASK_BLOCK = "blockUnlocked"

def _now():
    return time.time()


def _int(value, default=0):
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


def _args(params):
    """The third parameter of performAction is the list of the arguments (...rest of signedWorldAction)."""
    if isinstance(params, dict) and not all(str(k).isdigit() for k in params):
        return [params]
    if isinstance(params, dict):
        return [v for _, v in sorted((int(k), v) for k, v in params.items())]
    return list(params or [])


def _ids(value):
    """The array of THarvestNeighborhood. The client adds a "ch" property to every argument (addChecksumToParams),
    so an AMF array can come as a mixed array {0: id, 1: id, "ch": ...}."""
    if isinstance(value, dict):
        value = [v for _, v in sorted((int(k), v) for k, v in value.items() if str(k).isdigit())]
    result = []
    for value in value or []:
        if isinstance(value, (int, float)) and _int(value) not in result:
            result.append(_int(value))
    return result


def _world(user=None):
    return (user if user is not None else session['user_object'])["userInfo"]["world"]


def _player(user=None):
    return (user if user is not None else session['user_object'])["userInfo"]["player"]


def neighborhoods(user=None):
    return [o for o in _world(user)["objects"] if o.get("itemName") == ITEM]


def blocks_of(obj):
    """The blocks of a neighborhood object, created when missing: block1..block3, each a list of house objects."""
    blocks = obj.get("blocks")
    if not isinstance(blocks, dict):
        blocks = obj["blocks"] = {}
    for number in range(1, NUM_BLOCKS + 1):
        if not isinstance(blocks.get("block%d" % number), list):
            blocks["block%d" % number] = []
    return blocks


def houses_of(obj):
    blocks = obj.get("blocks") if isinstance(obj.get("blocks"), dict) else {}
    return [h for number in range(1, NUM_BLOCKS + 1) for h in blocks.get("block%d" % number, [])]


def unlocked_blocks(obj):
    """The blocks attribute of the object's state (NeighborhoodDialogState: data.blocks), 0 below the stages."""
    state = next((s for s in lookup_raw_state_machine(MACHINE)["state"] if s["-stateName"] == str(obj.get("state", 0))),
                 None)
    return _int(state.get("-blocks")) if state else 0


def slot_unlocked(obj):
    return len(obj.get("crewInfo") or []) >= NUM_CREW


def capacity(obj, block):
    return NUM_SLOTS if block != 1 or slot_unlocked(obj) else NUM_SLOTS - 1


def _states(house):
    """(state dict by stateName, the machine) of a house's state machine."""
    item = lookup_item_by_name(house["itemName"])
    values = item["stateMachineValues"]
    machine = lookup_state_machine(values["-stateMachineName"], values.get("define", []))
    return {s["-stateName"]: s for s in machine["state"]}, machine


def _is_house(item):
    return item.get("-type") == "building" and item.get("-subtype") == "residential"


def _built(house):
    """BehaviorState.isBuilt: not below the machine's builtState and not a buildingState state."""
    try:
        states, machine = _states(house)
    except (KeyError, ValueError):
        return False
    state = states.get(str(house.get("state", 0)))
    return state is not None and _int(state["-stateName"]) >= _int(machine.get("-builtState")) \
        and state.get("-buildingState") != "true"


def _status(house, now):
    """What the house is doing: the state after the automatic steps whose time has passed (click_next_state lets them
    run when the next click comes), when that state started (ms), the state that pays for a harvest, and whether the
    house can be harvested now. None for a house without a harvest cycle."""
    try:
        states, _ = _states(house)
        state = states[str(house.get("state", 0))]
    except (KeyError, ValueError):
        return None
    last = house.get("lastUpdated", 0) or 0
    while "-autoNext" in state and state["-stateName"] != state["-autoNext"]:
        duration = parse_duration(state.get("-duration", "0"))
        if last / 1000 + duration > now:
            break
        last += duration * 1000
        state = states[state["-autoNext"]]
    ready = state.get("-multiharvestable") == "true" and "-clickNext" in state
    cycle, seen = state, set()
    while not (cycle.get("-multiharvestable") == "true" and "-clickNext" in cycle):  # the next harvestable state
        if "-autoNext" not in cycle or cycle["-stateName"] in seen:
            return None
        seen.add(cycle["-stateName"])
        cycle = states[cycle["-autoNext"]]
    return {"state": state, "last": last, "ready": ready, "reward": states[cycle["-clickNext"]], "states": states,
            "harvest": cycle}


def harvest_info(obj, now=None):
    """The answer's harvest_info: {house id: {id, coins, xp, energy, duration, lastUpdated}}; duration is READY (-1) for
    a house that can be harvested, else the time of the state it waits in (parseTimeAsSeconds) from lastUpdated."""
    now = _now() if now is None else now
    info = {}
    for house in houses_of(obj):
        status = _status(house, now)
        if status is None:
            continue
        reward = status["reward"]
        info[str(house["id"])] = {
            "id": house["id"], "coins": _int(reward.get("-coins")), "xp": _int(reward.get("-xp")),
            "energy": _int(reward.get("-energy")),
            "duration": READY if status["ready"] else status["state"].get("-duration", "0"),
            "lastUpdated": status["last"]}
    return info


def info(obj, now=None):
    """The answer of every step: the world object with its blocks, crew, harvest_info and slot_unlocked."""
    data = copy.deepcopy(obj)
    blocks_of(data)
    data["crewInfo"] = list(obj.get("crewInfo") or [])
    data["slot_unlocked"] = slot_unlocked(obj)
    data["harvest_info"] = harvest_info(obj, now)
    return data


def progress_neighborhood():
    """QNBHD2's tasks: neighborhoodHouses (houses inside the building), blockUnlocked (the 5th slot of block 1)."""
    def progress(task, progress, i, extra, *args):
        if task["_action"] == TASK_HOUSES:
            total = min(sum(len(houses_of(o)) for o in neighborhoods()), _int(task["_total"]))
        elif task["_action"] == TASK_BLOCK:
            total = min(sum(1 for o in neighborhoods() if slot_unlocked(o)), _int(task["_total"]))
        else:
            return False
        extra["total"] = total
        return total != progress
    return progress


def update_neighborhood(user, new_quests, meta):
    """On login: the experiment, the quest that hands out BB24 (by level), the progress of the quest tasks."""
    if not settings.neighborhood:
        return
    user.setdefault("experiments", {}).update(EXPERIMENTS)
    if _player(user).get("level", 0) >= MIN_LEVEL:
        new_quest_with_sequels(GIFT_QUEST, new_quests, meta, force=True)
    now = _now()
    for obj in neighborhoods(user):  # the timer of the "coins ready" icon reads harvest_info of the loaded object
        if unlocked_blocks(obj):
            blocks_of(obj)
            obj["harvest_info"] = harvest_info(obj, now)
    handle_quest_progress(meta, progress_neighborhood())


def crew_cost():
    """<crewCostTemplate crew="neighborhood" slotcost> (CrewManager.getCrewTemplateCost without an experiment)."""
    for template in simple_list(game_settings['settings']['crewCostTemplates']['crewCostTemplate']):
        if template['-crew'] == "neighborhood" and '-experiment' not in template:
            return _int(template['-slotcost'])
    return 0


def after_staff_position(obj, crew_before, meta):
    """The generic staffPosition step added a crew place to the object: CrewManager.buyCrewSlot took CREW_COST cash on
    the client (TStaffPosition does not send the cost). Without the cash the place is taken back."""
    if not settings.neighborhood or obj.get("itemName") != ITEM:
        return
    crew = obj.get("crewInfo") or []
    if len(crew) <= len(crew_before):
        return
    player, cost = _player(), crew_cost()
    if player["cash"] < cost:
        print("Neighborhood crew place not paid: cash", player["cash"], "cost", cost)
        obj["crewInfo"] = list(crew_before)
        return
    player["cash"] -= cost
    handle_quest_progress(meta, progress_neighborhood())


def _house_in_world(world, house_id):
    return next((o for o in world["objects"] if o["id"] == house_id), None)


def _add(obj, args, meta):
    world = _world()
    item = args[0] if args and isinstance(args[0], dict) else {}
    block = _int((args[1] if len(args) > 1 and isinstance(args[1], dict) else {}).get("block"))
    house = _house_in_world(world, _int(item.get("id"), None))
    if house is None or not 1 <= block <= unlocked_blocks(obj):
        print("Ignoring addItem: no such house or block", item.get("id"), block)
        return
    try:
        residential = _is_house(lookup_item_by_name(house["itemName"]))
    except ValueError:
        residential = False
    blocks = blocks_of(obj)["block%d" % block]
    if not residential or not _built(house) or len(blocks) >= capacity(obj, block):
        print("Ignoring addItem: not a built house or the block is full", house["id"], block)
        return
    world["objects"].remove(house)
    blocks.append(house)
    print("Neighborhood", obj["id"], "block", block, "got house", house["id"])
    handle_quest_progress(meta, progress_neighborhood())


def _remove(obj, args, meta):
    item = args[0] if args and isinstance(args[0], dict) else {}
    house_id = _int(item.get("id"), None)
    for number in range(1, NUM_BLOCKS + 1):
        houses = blocks_of(obj)["block%d" % number]
        house = next((h for h in houses if h["id"] == house_id), None)
        if house is not None:
            position = item.get("position")
            if isinstance(position, str) and len(position.split(",")) == 3:
                house["position"] = position  # the spot the player chose (GameDataComponent.getSaveObject)
            houses.remove(house)
            _world()["objects"].append(house)
            print("Neighborhood", obj["id"], "gave back house", house_id, "at", house["position"])
            handle_quest_progress(meta, progress_neighborhood())
            return
    print("Ignoring removeItem: house", house_id, "is not inside")


def _harvest(obj, args, meta):
    now = _now()
    ids = _ids(args[0] if args else [])
    blocks = blocks_of(obj)
    ready = []  # (block, house, status)
    for number in range(1, NUM_BLOCKS + 1):
        for house in blocks["block%d" % number]:
            status = _status(house, now)
            if house["id"] in ids and status is not None and status["ready"]:
                ready.append((number, house, status))
    energy = sum(_int(status["reward"].get("-energy")) for _, _, status in ready)
    player = _player()
    if not ready or player["energy"] + energy < 0:  # PlayerResources.checkResourceAmount("energy", ...)
        print("Ignoring harvest: nothing ready or not enough energy", len(ready), energy, player["energy"])
        return
    coins = {}
    for number, house, status in ready:
        do_state_rewards(status["reward"], None, meta)
        coins[number] = coins.get(number, 0) + _int(status["reward"].get("-coins"))
        _after_harvest(house, status, now, meta)
    for number, delta in sorted(coins.items()):  # NeighborhoodDialog.onHarvestFinal: a full block pays a bonus
        bonus = int(BONUS[number - 1] * delta / 100)
        if len(blocks["block%d" % number]) == NUM_SLOTS and bonus > 0:
            do_state_rewards({"-coins": str(bonus)}, None, meta)
    print("Neighborhood", obj["id"], "harvested", [h["id"] for _, h, _ in ready], "energy", energy)


def _after_harvest(house, status, now, meta):
    """The click on the harvestable state: its clickNext state pays (done by the caller), then the automatic steps
    without a duration run and pay (click_next_state), the house ends in the maturing state with lastUpdated = now."""
    states = status["states"]
    next_id = status["harvest"]["-clickNext"]
    state = states[next_id]
    while "-autoNext" in state and next_id != state["-autoNext"] and state.get("-duration", "0") in ("0", "0s"):
        next_id = state["-autoNext"]
        state = states[next_id]
        do_state_rewards(state, None, meta)
    house["state"] = next_id
    house["lastUpdated"] = now * 1000


def action_response(step, object_id, params, meta):
    """performAction NeighborhoodInfo / addItem / removeItem / harvest; the answer is the neighborhood object."""
    response = {"errorType": 0, "userId": 1, "metadata": meta, "data": {"id": object_id}}
    obj = next((o for o in neighborhoods() if o["id"] == object_id), None)
    if obj is None or not unlocked_blocks(obj):
        print("Ignoring", step, "for", object_id, ": not a finished neighborhood")
        return response
    args = _args(params)
    if step == "addItem":
        _add(obj, args, meta)
    elif step == "removeItem":
        _remove(obj, args, meta)
    elif step == "harvest":
        _harvest(obj, args, meta)
    response["data"] = info(obj)
    return response
