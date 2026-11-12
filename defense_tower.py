"""Defense Tower (DT1, DT2): the tower's timer, the quests that hand the towers out, the energy drink (B48) that runs it.

Everything here is off unless the server runs with --defensetower (init_settings.defensetower). With the flag off
a login and the occupation answer are the same as without this module (tested). The one thing that does not look at
the flag is the performAction step defenseTimeExtend itself: only a tower sends it, and before this module the
server crashed on it (the generic path reads its parameter as a referenceItem/isGift list entry).

What the client does (ZGame.109338.swf; the server only stores what the client did):
- DT1 and DT2 are not buyable. Quest Q130D (experiment empire_defense_tower_feature == 2, level 10) rewards DT1,
  Q130E (empire_defense_tower_2_feature == 2, level 25) rewards DT2; both are autoComplete quests, and a quest that
  activates only for those experiments is the only way in (the XML gives no other source). The server has to set the
  experiments: ExperimentsManager.validateItem / the quests' activateExperimentNeeded.
- DT3 "Direct Relief" has <directPay>: Store.addComponent shows the normal buy button (coins, wood, nrare1 of its
  <cost>) only for an item that is neither usesCash nor directPay; a directPay item gets a button labelled "<price>
  USD" whose click is Store.onDirectPayClick -> doDirectPayItem -> PromoManager.onDialogAccept ->
  ExternalInterface.call("openInAppPurchaseAPI", ...), real money through the browser page. templates/js/empires.js
  has that function as a stub that only logs. So DT3 cannot be bought with the listed resources, and nothing here
  starts the experiment empire_defense_tower_3_feature (without it ExperimentsManager.validateItem hides DT3 from
  the store, and no dead USD button is shown).
- A tower is a building whose state machine (DefaultDefenseTowerStateMachine, state 8 "idle") is the class
  DefenseTowerDialog = DefenseTowerDialogState. DT1/DT2 first need their building parts (BuildingPartsDialog,
  parts_building.py). Clicking the finished tower at home opens PU_DefenseTower.swf (DefenseTowerImmunityExtend).
- The tower is active while the world object's defenseTowerExpTS (seconds, DefenseTowerDialogState.<init> reads
  m_gameObject.defenseTowerExpTS) is in the future (isActive: m_expTS > serverTime / 1000). The only other place this
  number comes from is the client itself: DefenseTowerDialogState.updateState sets m_expTS = (now if not active, else
  m_expTS) + m_extensionSeconds, where m_extensionSeconds is the extensionTime of the tower's extensionTimeInfo
  item (B48, "8h" = 28800 seconds; GameItem.extensionTimeSeconds). The dialog has extensionTimeInfo/maxSlots slots
  (DT1 3, DT2 4, DT3 4), slotsInUse = ceil(remaining / 28800), and offers the buy button only on the first free slot
  (DefenseTowerImmunityExtend.createCards).
- The two buttons: "use" (onHireClicked, only with a B48 in the inventory) removes one B48 from the client's inventory
  and dispatches USE_ITEM; "buy" (onBuyClicked -> buyPart -> Player.buyItem(B48, true)) takes the item's cash (5)
  from the client's cash and dispatches BUY_ITEM, nothing is added to the inventory. Both end in
  DefenseTowerDialogState.onItemUsed / onItemPurchased -> updateState and TDefenseTowerTimeExtend(entity, buy):
  performAction step "defenseTimeExtend", third parameter {buy: 1 or 0} (TDefenseTowerTimeExtend.<init>, perform).
  The server does the same: takes the B48 or the cash, and moves defenseTowerExpTS.
  "defenseTimeChanged" (DEFENSE_TIME_CHANGED) is only the name of a local client event, nothing is stored for it.

What the tower does (area immunity, GameItem.isAreaImmunityBuilding = the XML's area_immunity):
- PVPManager.updateAreaImmunitySingle puts the rectangle of an active tower (getAreaImmunityRectangle, defenseRangeX
  / defenseRangeY tiles around it) on the island being shown; PVPManager.isValidOccupationLocation /
  canActivateAreaImmunity refuse an invasion spot that overlaps it. All of that is client code: updateAreaImmunitySingle
  asks DefenseTowerDialogState.isActive(), which reads the tower's defenseTowerExpTS (only DefenseTowerDialogState and
  DefenseTowerImmunityExtend read that field). Whether it works on an island other than the player's own is not
  tested.
- TPVPOccupationPlace.onComplete knows the answer error ERR_CANT_INVADE_AREA_IMMUNE (108), the case where the tower
  was switched on after the invader's client had loaded the island. Not done here (see below).
- On this server nobody invades the player's island: bot_empires.py bots are only invaded (their saves are
  rebuilt from the bot state), no bot code writes to pvp.invaders of the player, and occupation_place_response writes
  an invasion into the save of the island the player attacks. A second local save that invades the first one is the
  only case, and then the invader's own client reads the tower from the served island and refuses the spot. So the
  tower has no effect on gameplay here except its timer, the quests below and the look of the island. The
  defense-tower repel calls (acceptDefenseTowerRepel, rejectDefenseTowerRepel; an invasion entry whose defender is
  PVPManager.DEFENSE_TOWER_FAKE_USER_ID) need such an invasion and stay the empty answers of empires-server.py.

Quests of the towers (questSettings): Q130D -> Q0770 (place DT1, rewards B48) -> Q0771 -> Q0227 -> Q0228 (own a B48);
Q130E -> Q0229 -> Q0230. Their tasks countDefenseTowerActive (item DT1, DT2 or "DT1,DT2", total) and
pvpAttackWithDefenseTowerActive (item DT1, total) are not known to the client (no such string in the swf: quest
progress is computed by the server). Not verified in the client, so read from the names only: countDefenseTowerActive
= the number of placed towers of those items that are active; pvpAttackWithDefenseTowerActive = one occupation
placed on a player (PVPService.occupationPlace) while a tower of that item is active.

Not done: the server side check that answers ERR_CANT_INVADE_AREA_IMMUNE (needs the iso size of the tower's sprite,
which is only in the client). Not tried in the game.
"""
import math
import time

from flask import session

import init_settings as settings
import quest_engine
from game_settings import lookup_item_by_code, lookup_item_by_name
from quest_engine import handle_quest_progress, new_quest_with_sequels
from state_machine import parse_duration

EXPERIMENTS = {"empire_defense_tower_feature": 2, "empire_defense_tower_2_feature": 2}  # activateExperimentNeeded of Q130D, Q130E
FIELD = "defenseTowerExpTS"  # DefenseTowerDialogState.<init>
STEP = "defenseTimeExtend"  # TDefenseTowerTimeExtend.perform
GIFT_QUESTS = {"Q130D": 10, "Q130E": 25}  # the quests that hand out DT1 and DT2, and their <requires type="level">
TASK_ACTIVE = "countDefenseTowerActive"
TASK_ATTACK = "pvpAttackWithDefenseTowerActive"

# the two gift quests are started by this module only: the quest engine keeps at most 20 quests open and would skip
# them ("Skipping Q130D too many open quests") for a player with many open quests (matches_requirement skips these)
quest_engine.gated_quests.update(GIFT_QUESTS)


def _user(user=None):
    return user if user is not None else session['user_object']


def _tower_item(world_object):
    """The GameItem of a world object if it is a tower (GameItem.extensionTimeInfo), else None."""
    try:
        item = lookup_item_by_name(world_object["itemName"])
    except ValueError:
        return None
    return item if item.get("extensionTimeInfo") else None


def extension(item):
    """(extension item, seconds per slot, slots) of a tower: GameItem.extensionTimeItem / extensionTimeSeconds /
    extensionTimeSlots."""
    info = item["extensionTimeInfo"]
    part = lookup_item_by_code(info["-item"])
    seconds = parse_duration(part["extensionTime"]) if part.get("extensionTime") else 0
    return part, seconds, int(info["-maxSlots"])


def is_active(world_object, now=None):
    """DefenseTowerDialogState.isActive: defenseTowerExpTS is in the future."""
    return (world_object.get(FIELD) or 0) > (time.time() if now is None else now)


def active_towers(codes, user=None):
    """The placed towers of the given item codes that are active."""
    names = {lookup_item_by_code(code)["-name"] for code in codes}
    return [o for o in _user(user)["userInfo"]["world"]["objects"] if o.get("itemName") in names and is_active(o)]


def progress_active_towers():
    """countDefenseTowerActive: item is a code or "DT1,DT2", the task counts the active towers among them."""
    def progress(task, progress, i, extra, *args):
        if task["_action"] != TASK_ACTIVE or progress >= int(task["_total"]):
            return False
        total = min(len(active_towers(task["_item"].split(","))), int(task["_total"]))
        extra["total"] = total
        return total != progress
    return progress


def progress_attack():
    """pvpAttackWithDefenseTowerActive: one more when the player places an occupation with a tower of the item active."""
    def progress(task, progress, i, extra, *args):
        return task["_action"] == TASK_ATTACK and progress < int(task["_total"]) \
            and bool(active_towers(task["_item"].split(",")))
    return progress


def update_defense_tower(user, new_quests, meta):
    """On login: the experiments of the tower quests, the quests that give DT1 and DT2 (by level), and the towers that
    are already running count for their quests."""
    if not settings.defensetower:
        return
    user.setdefault("experiments", {}).update(EXPERIMENTS)
    level = user["userInfo"]["player"].get("level", 0)
    for name, required in GIFT_QUESTS.items():
        if level >= required:
            new_quest_with_sequels(name, new_quests, meta, force=True)
    handle_quest_progress(meta, progress_active_towers())


def after_occupation(meta):
    """PVPService.occupationPlace came in: the attack task of the tower quests."""
    if settings.defensetower:
        handle_quest_progress(meta, progress_attack())


def action_response(step, object_id, params, meta):
    """performAction defenseTimeExtend; its parameter (empires-server.first_param) is {buy: 1 | 0}."""
    data = {"id": object_id}
    response = {"errorType": 0, "userId": 1, "metadata": meta, "data": data}
    user = session['user_object']
    world_object = next((o for o in user["userInfo"]["world"]["objects"] if o["id"] == object_id), None)
    item = _tower_item(world_object) if world_object else None
    if item is None:
        print("Ignoring", step, "for", object_id, ": not a defense tower")
        return response
    part, seconds, slots = extension(item)
    now = time.time()
    active = is_active(world_object, now)
    used = math.ceil((world_object[FIELD] - now) / seconds) if active and seconds else 0
    if seconds <= 0 or used >= slots:
        print("Ignoring", step, "for", object_id, ": no free slot")
        return response
    player = user["userInfo"]["player"]
    if (params or {}).get("buy"):
        price = int(part.get("cost", {}).get("-cash", 0))
        if player["cash"] < price:
            print("Ignoring", step, "for", object_id, ": not enough cash")
            return response
        player["cash"] -= price
    else:
        items = player["inventory"]["items"]
        if items.get(part["-code"], 0) < 1:
            print("Ignoring", step, "for", object_id, ": no", part["-code"])
            return response
        items[part["-code"]] -= 1  # Player.removeInventoryItem keeps a 0
    world_object[FIELD] = int((world_object[FIELD] if active else now) + seconds)
    print("Defense tower", object_id, "active until", world_object[FIELD])
    handle_quest_progress(meta, progress_active_towers())
    return response
