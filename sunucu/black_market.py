"""Black Market part trade (BlackMarketHelperService.tradeForPart, TBlackMarketTradePart(itemCode, partCode)).

BlackMarketTradeSlot.onTradeClicked changes the player locally first: removeParts() takes every requirement of the part
(<blackmarketItems><item code><part code><require type count>) and then Player.addToInventory(part code) adds one part.
The server has to store the same, or the next load gives the scrap and resources back and takes the part away:
- type "scrap": Player.removeInventoryItem("SC01", count) (BlackMarketContractScreen.SCRAPCODE).
- type "nrareN": WorldResourceManager.resourceFromRareResource: the rare resource N + rareResourceType (the player's
  playerResourceType, 3 = aluminum for a new player) places along the ores, WorldResourceManager.updateResourceAmount
  (type, -count).
- any other type ("coins"): updateResourceAmount(type, -count).
The client lets the player trade only with every requirement in hand (checkHasAllItems); the server does nothing when
one is missing.
"""
from flask import session

from game_settings import game_settings

SCRAP_CODE = "SC01"  # BlackMarketContractScreen.<cinit> SCRAPCODE
FIRST_ORE_TYPE = 3  # playerResourceType 3 is the first ore (aluminum)


def _as_list(value):
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def find_part(item_code, part_code):
    """The <part> of <blackmarketItems><item code=item_code>, None if there is none."""
    for item in _as_list((game_settings['settings'].get('blackmarketItems') or {}).get('item')):
        if item.get("-code") == item_code:
            for part in _as_list(item.get("part")):
                if part.get("-code") == part_code:
                    return part
    return None


def resource_name(require_type):
    """The world resource a requirement of that type takes (resourceFromRareResource for "nrareN")."""
    if not require_type.startswith("nrare"):
        return require_type
    ores = session['user_object']["userInfo"]["world"]["resourceOrder"]
    rare_type = session['user_object']["userInfo"]["player"]["playerResourceType"]
    return ores[(int(require_type[5:]) + rare_type - FIRST_ORE_TYPE) % len(ores)]


def trade_response(params):
    response = {"errorType": 0, "userId": 1, "metadata": {"newPVE": 0}, "data": []}
    part = find_part(params[0], params[1]) if len(params) >= 2 else None
    if part is None:
        print("Black market: no part", params)
        return response
    user_object = session['user_object']
    items = user_object["userInfo"]["player"]["inventory"]["items"]
    resources = user_object["userInfo"]["world"]["resources"]
    costs = []  # (container, key, count)
    for require in _as_list(part.get("require")):
        count = int(require.get("-count", 0))
        if require.get("-type") == "scrap":
            costs.append((items, SCRAP_CODE, count))
        else:
            costs.append((resources, resource_name(require.get("-type")), count))
    if any(container.get(key, 0) < count for container, key, count in costs):
        print("Black market: not enough to trade for", params[1])
        return response
    for container, key, count in costs:
        container[key] = container.get(key, 0) - count
    items[params[1]] = items.get(params[1], 0) + 1
    print("Black market: traded for", params[1])
    return response
