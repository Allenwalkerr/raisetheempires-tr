"""Bot raids: while the player is away a bot empire (bot_empires.py) occupies a part of the island.

Off unless the server runs with --botraids (or botraids = true in RaiseTheEmpires.ini [Features]). With the flag off
nothing is added, and the invasions left by bots are lifted at the next login.

An invasion is the game's own (occupation.py): a flag on the island, buildings around it cost twice the energy, and a
click on the flag offers the battle or the call for help. Nothing is taken and nothing is lost by leaving it alone,
and it ends by itself.

From the game's data: strangers fight from GlobalPVPMinLevel on, with the player's consent (globalPVPOptIn, the
switch in the strangers window) and never under the shield of the Embassy; <pvpOccupationLimits> says how many can
hold the island at once by the player's level; GlobalPVPInvasionDuration ends an invasion. The spot follows
PVPManager.isValidOccupationLocation: unlocked land, clear of other invasions, of the area of an active Defense
Tower and of the buildings that area touches. The invaders are the bot's squad of the day (bot_empires.defense_fleet), an even match for the player.

Our own rules (the original raids were made by people): a raid comes at a login, at most one, and not before
`hours` ([Raids] hours in the ini, PVPPillageCooldown = 4 hours by default, never less than one) have passed since the
one before or since the feature was turned on; it goes for a building."""
import random
import time

from flask import session

import bot_empires
import init_settings as settings
import pvp_immunity
from game_settings import game_settings, lookup_item_by_name
from occupation import STATUS_OCCUPIED, areas, is_built, is_pillageable, object_rectangle, overlap
from state_machine import parse_duration

EXPANSION_TILES = 8  # MathUtils.EXPANSION_CELL_NUMTILES
MIN_HOURS = 1


def _settings():
    return game_settings['settings']['gamesettings']


def interval():
    """Seconds between two raids."""
    if settings.raid_hours is None:
        return int(_settings()["-PVPPillageCooldown"])
    return max(MIN_HOURS, settings.raid_hours) * 3600


def max_invasions(level):
    limits = game_settings['settings']['pvpOccupationLimits']['info']
    return max((int(i["-maxOccupations"]) for i in limits if int(level) >= int(i["-victimMinLevel"])), default=0)


def _is_unlocked(world, expansions, x, y):
    index = x // EXPANSION_TILES + y // EXPANSION_TILES * (int(world.get("sizeX", 200)) // EXPANSION_TILES)
    return 0 <= index >> 5 < len(expansions) and bool(int(expansions[index >> 5]) >> (index & 31) & 1)


def _protected_areas(objects, now):
    """PVPManager.getAreaImmunityRectangle of the active towers (DefenseTowerDialogState.isActive) and of the finished
    Amity Naval Station (DecoBuildableDefenseState, protection "always")."""
    for world_object, item, rectangle in objects:
        if item.get("-area_immunity") != "true":
            continue
        active = (world_object.get("defenseTowerExpTS") or 0) > now if item.get("extensionTimeInfo") \
            else is_built(world_object, item)
        if active:
            x, y, width, height = rectangle
            range_x, range_y = int(item["defenseRangeX"]), int(item["defenseRangeY"])
            yield x + (width - range_x) // 2, y + (height - range_y) // 2, range_x, range_y


def spots(user, now):
    """Where the invaders can land: squares with a building in the middle."""
    world, size = user["userInfo"]["world"], int(_settings()["-PVPInvasionAreaSize"])
    expansions = user["userInfo"]["player"]["expansions"]["data"]
    objects = []
    for world_object in world["objects"]:
        try:
            item = lookup_item_by_name(world_object["itemName"])
        except ValueError:
            continue
        rectangle = object_rectangle(world_object, item)
        if rectangle:
            objects.append((world_object, item, rectangle))
    protected = list(_protected_areas(objects, now))
    # AreaImmuneComponent: a building the tower's area touches is protected as a whole
    protected += [rectangle for _, item, rectangle in objects
                  if is_pillageable(item) and any(overlap(rectangle, area) for area in protected)]
    taken = areas(user["pvp"]["invaders"]) + protected
    found = []
    for _, item, (x, y, width, height) in objects:
        if item.get("-type") != "building" or not is_pillageable(item):
            continue
        x, y = x + (width - size) // 2, y + (height - size) // 2
        corners = [(x + i, y + j) for i in (0, size - 1) for j in (0, size - 1)]
        if x >= 0 and y >= 0 and x + size <= int(world.get("sizeX", 200)) and all(_is_unlocked(world, expansions, *corner) for corner in corners) \
                and not any(overlap((x, y, size, size), area) for area in taken):
            found.append((x, y))
    return found


def _is_past(timestamp, now):
    """A time in a save that can be counted from: not missing, and not ahead because the clock was put back."""
    return isinstance(timestamp, (int, float)) and timestamp <= now


def _lift(invaders, now=None):
    """Ends the bots' invasions: all, or those that are over (or whose start or place is not known)."""
    duration = parse_duration(_settings()["-GlobalPVPInvasionDuration"])
    for key in [k for k in invaders if bot_empires.lookup_bot(k[1:])]:
        started = invaders[key].get("ts") if areas({key: invaders[key]}) else None
        if now is None or not _is_past(started, now) or started + duration <= now:
            del invaders[key]


def _raid(user, now):
    player, invaders = user["userInfo"]["player"], user["pvp"]["invaders"]
    immunity = user["pvp"].get("immunity")
    if int(player["level"]) < int(_settings()["-GlobalPVPMinLevel"]) or not user.get("globalPVPOptIn", True) \
            or (isinstance(immunity, dict) and pvp_immunity.is_immune(immunity)) \
            or len(areas(invaders)) >= max_invasions(player["level"]):
        return
    free = [bot for bot in bot_empires.bots() if "u" + str(bot["uid"]) not in invaders]
    landings = spots(user, now)
    if not free or not landings:
        return
    bot, (x, y) = random.choice(free), random.choice(landings)
    invaders["u" + str(bot["uid"])] = {
        "ts": now, "pillTS": now, "status": STATUS_OCCUPIED, "pos": "%d,%d" % (x, y),
        "size": int(_settings()["-PVPInvasionAreaSize"]), "chID": str(bot["uid"]),
        "attacker_fleet": bot_empires.defense_fleet(bot)}
    print("Bot raid:", bot["name"], "level", bot_empires.level(bot), "at", x, y)


def update_raids(user):
    """On login. The client shows the name and the portrait of the invaders it finds in globalPVPInfos."""
    invaders, now = user["pvp"]["invaders"], time.time()
    user.pop("globalPVPInfos", None)
    if not settings.botraids:
        _lift(invaders)
        session.pop("bot_raids", None)
        return
    _lift(invaders, now)
    raids = session.get("bot_raids")
    if not isinstance(raids, dict) or not _is_past(raids.get("last"), now):  # new here
        session["bot_raids"] = {"last": now}
    elif now - raids["last"] >= interval():
        session["bot_raids"] = {"last": now}
        _raid(user, now)
    user["globalPVPInfos"] = [bot_empires.info(bot) for bot in bot_empires.bots() if "u" + str(bot["uid"]) in invaders]
