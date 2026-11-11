"""Limited Edition Unit Factory (item LEF1 "LE Unit Factory 01", experiment empire_le_factory variant 3): every week
four formerly limited-edition units can be built from parts.

Everything here is off unless the server runs with --lefactory (init_settings.lefactory). With the flag off nothing
of this module touches a save.

THE CATALOG IS NOT THE ORIGINAL. Zynga's server chose the four units and the part counts each week; that data is in no
file we have (the client only shows what the login answer carries). The rule below is OUR OWN, deterministic, and the
project owner approved it knowing that. Its only sources are facts from the fan wiki: the factory sells four formerly
limited-edition units, the selection rotates at random every 7 to 14 days, and each unit needs 4 different parts in
varying amounts (the parts are the items L034..L041, subtype leunitfactorypart). The 7-day length, the random.Random
seeding, the pool and the count formula are our choices.

The rule:
- Pool: items named LE_* that are army / air / navy units (type Buildable), without villain, mega, titan or weapon
  types, that can be bought at all (buyable != false) and whose icon and map image exist under assets/ (the unit
  card of the client loads image "icon"). Sorted by item code.
- week = floor(unix time / (7 * 86400)); rng = random.Random(week).
- rng.sample(pool, 4) gives the four units. For each one in turn: rng.sample of the 8 parts, 4 of them, the order is
  partIndex 0..3; then for each part in that order partCount = rng.randint(2, 4) + min(4, requiredLevel // 15)
  (requiredLevel of the unit in the XML, 0 if absent).
- lufEndDate = the start of the next week; extendTime can push it a day further inside the same week; a new week
  starts from scratch (player.leFactory = {week, endDate, unlocked}).

How the client runs it (ZGame.109338.swf; the server only stores what the client did):
- Login: Player.loadObject calls LEUnitFactoryManager.init(player), which keeps player.lufCodes
  {"LUF1": unitCode ... "LUF4"} (PartsLEUnitItem.<init>: slot = number after "F" minus 1, always 4 slots),
  player.lufEndDate (seconds; LEUnitSelectionScreen.initClock counts down to it minus timeWarpSeconds),
  player.lufZRTData {unitCode: {"unitParts": {partCode: {"partIndex": i, "partCount": n}}}}
  (LEUnitFactoryManager.getPartCodeForIndex / getPartCountForIndex, partIndex 0..3; PartsLEUnitItem.numParts 4) and
  player.lufCodesLevelUnlocked {unitCode: true}.
- Extending: LEUnitSelectionScreen.onExtendButtonClick, if the player can pay 20 cash, adds the transaction
  TLEUnitFactoryExtendTime (performAction step extendTime, third parameter null) and calls
  LEUnitFactoryManager.extendTime: now = serverTime / 1000 + timeWarpSeconds; if now > lufEndDate then
  lufEndDate = now; cash -= 20; lufEndDate += 24 * 3600 (offsets 0-81). The server does the same.
- Level gate: LEUnitSlot.onUnlockLevelClicked takes unit.contractCost cash (GameItem.contractCost ->
  UnitContractUnlockManager.unlockContractCost: unit cash times contractUnlockMultiple (4 in gameSettings; the
  contractMultiple of the XML and the mech price test only apply to units that have them / to mega units)), then
  LEUnitSelectionScreen.onUnlockLevelGate adds TLEUnitFactoryUnlockLevelGate (performAction step unlockLevelGate,
  third parameter {unitCode}) and LEUnitFactoryManager.setLevelUnlocked(unitCode). The server takes the same cash
  and stores the flag. Nothing reads the flag back (isLevelUnlocked has no callers), so it only matters for the
  login answer.
- Building: LEUnitPartsGather.onFinishClick -> LEUnitFactoryManager.startBuildPlacement -> a normal GMObjectPlace with
  source SOURCE_BUILDING; after OBJECT_PLACED_CLIENT, deductParts takes partCount of every part from the inventory
  (Player.removeInventoryItem) and completePartsItem shows the "unit complete" popup.

NOT DONE: taking the parts on the server. The only thing the server hears of a placement is the normal
performAction step "place" (TDecorationPlace: {isGift: false, isStorageWithdrawal: 0, isInventoryWithdrawal: 0}, plus
statsInfo only if the placement had one; GMObjectPlace is built with statsInfo null here). A unit coming out of a
barracks (SimpleClickBuildingState.handleClick), the black market (BlackMarketUnitContactSlot.onBuildClicked) and the
store send exactly the same request, and removeInventoryItem sends nothing. So no field tells a factory placement from
the others; taking parts by guessing could eat parts of someone who placed a unit another way. Therefore the parts are
taken only on the client: after F5 they are back in the inventory. (The generic place step also takes the unit's cash
price on the server, which the client does not take for SOURCE_BUILDING; that is the old behaviour for every unit
placed from a building and is not changed here.) Not verified: that the real server had a signal we cannot see.

Not verified (not visible in the client): the real catalog, the real week length, whether timeWarpSeconds is player
"warpSeconds" (it is ignored here), and everything above in the game itself.
"""
import functools
import random
import time

import init_settings as settings
from flask import session
from game_settings import game_settings, lookup_item_by_code

EXPERIMENTS = {"empire_le_factory": 3}  # <requiredExperiment name="empire_le_factory" variants="3"/> of LEF1
STEPS = ("extendTime", "unlockLevelGate")
WEEK = 7 * 86400
PARTS = ["L%03d" % i for i in range(34, 42)]  # LEBuildingPart034..041
SLOTS = 4
PARTS_PER_UNIT = 4
EXTEND_COST = 20  # cash, LEUnitSelectionScreen.onExtendButtonClick (pushbyte 20)
EXTEND_SECONDS = 24 * 60 * 60  # LEUnitFactoryManager.extendTime offsets 68-76
EXCLUDED_TYPES = ("villain", "mega", "titan", "weapon")


def _now():
    return time.time()


def _week(now):
    return int(now // WEEK)


def _player(user=None):
    return (user if user is not None else session['user_object'])["userInfo"]["player"]


def _images(item):
    images = item.get("image") or []
    return images if isinstance(images, list) else [images]


def _has_image(item, names=("icon", "sw")):
    import quest_trees  # imported late: it reads the whole game data when loaded
    urls = [i.get("-url") for i in _images(item) if i.get("-name") in names]
    return bool(urls) and all(u and quest_trees._asset_exists(u) for u in urls)


@functools.lru_cache(maxsize=None)
def pool():
    """The units the factory can offer (see the docstring), sorted by item code."""
    units = []
    for item in game_settings['settings']['items']['item']:
        if not item.get("-name", "").startswith("LE_") or item.get("-type") != "Buildable" \
                or item.get("-subtype") not in ("army", "air", "navy") or item.get("-buyable") == "false":
            continue
        types = str((item.get("unit") or {}).get("-type", ""))
        if not types or any(t in types for t in EXCLUDED_TYPES) or not _has_image(item):
            continue
        units.append(item["-code"])
    return sorted(units)


def catalog(week):
    """The four units of a week with their parts: [(unitCode, [(partCode, partCount) in partIndex order])]."""
    rng = random.Random(week)
    result = []
    for code in rng.sample(pool(), SLOTS):
        bonus = min(4, int(lookup_item_by_code(code).get("requiredLevel") or 0) // 15)
        parts = [(part, rng.randint(2, 4) + bonus) for part in rng.sample(PARTS, PARTS_PER_UNIT)]
        result.append((code, parts))
    return result


def _state(user, week):
    state = _player(user).get("leFactory")
    if not isinstance(state, dict) or state.get("week") != week:
        state = _player(user)["leFactory"] = {"week": week, "endDate": (week + 1) * WEEK, "unlocked": {}}
    return state


def update_le_factory(user):
    """On login: the experiment and the fields of the week's catalog (player.luf*)."""
    if not settings.lefactory:
        return
    user.setdefault("experiments", {}).update(EXPERIMENTS)
    week = _week(_now())
    state = _state(user, week)
    player = _player(user)
    units = catalog(week)
    player["lufCodes"] = {"LUF%d" % (i + 1): code for i, (code, parts) in enumerate(units)}
    player["lufZRTData"] = {code: {"unitParts": {part: {"partIndex": i, "partCount": count}
                                                 for i, (part, count) in enumerate(parts)}}
                            for code, parts in units}
    player["lufEndDate"] = state["endDate"]
    player["lufCodesLevelUnlocked"] = dict(state["unlocked"])


def unlock_cost(code):
    """GameItem.contractCost: the unit's cash times contractUnlockMultiple (4)."""
    multiple = int(game_settings['settings']['gamesettings'].get('-contractUnlockMultiple', 4))
    return int(lookup_item_by_code(code)["cost"]["-cash"]) * multiple


def action_response(step, object_id, params, meta):
    """performAction steps of the factory; the third parameter is null (extendTime) or {unitCode}."""
    response = {"errorType": 0, "userId": 1, "metadata": meta, "data": {"id": object_id}}
    if not settings.lefactory:
        return response
    player = _player()
    state = _state(session['user_object'], _week(_now()))
    if step == "extendTime":
        if player["cash"] < EXTEND_COST:  # the client sends it only if it could pay
            print("Ignoring extendTime: cash", player["cash"])
            return response
        now = int(_now())
        state["endDate"] = max(state["endDate"], now) + EXTEND_SECONDS  # extendTime: if now > end then end = now
        player["cash"] -= EXTEND_COST
        player["lufEndDate"] = state["endDate"]
    else:
        code = (params or {}).get("unitCode")
        if code not in (player.get("lufCodes") or {}).values() or code in state["unlocked"] \
                or player["cash"] < unlock_cost(code):
            print("Ignoring unlockLevelGate", code)
            return response
        player["cash"] -= unlock_cost(code)
        state["unlocked"][code] = True
        player["lufCodesLevelUnlocked"] = dict(state["unlocked"])
    return response
