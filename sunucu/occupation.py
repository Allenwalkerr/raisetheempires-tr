"""What an invasion of the player's own island does (pvp.invaders "u" + uid, status 2), as the client plays it:

- Work on an occupied building costs PVPActionPenaltyEnergyMult (2) times the energy: YieldHelper.getEnergyRequirement
  when BehaviorState.isPVPInfluenced, which is PillageableComponent.underPVPInfluence. BuildingEntity.createEntity
  gives that component to the items with a GameItem.pillageType (the <pillageTypes> of the xml), and an occupation
  marks whatever overlaps its square of `size` tiles from `pos` (PVPManager.dispatchObjectEvent,
  BuildManager.getObjectsOverlappingVolume).
- Beating the invaders pays the reward "manualDefend" of <pvpRewards>
  (PVPOccupationMarkerHomeComponent.onInvasionRepelHandled, only for a won battle: giveRepelReward), times
  PVPManager.AccelerationPillageMultiplier (3 with a running Acceleration Center) + DecorationsManager.
  getRepelMultiplier (1, and more with a finished MI6) - 1.
- A full crew of helpers repels them without a battle and without a reward (PVPManager.completeSocialRepel).

Nothing is taken from the invaded player: the client has no such rule."""
import time

from flask import session

from game_settings import game_settings, lookup_item_by_name, lookup_state_machine

STATUS_OCCUPIED = 2
ACCELERATION_MACHINE = "AccelerationCenterStateMachine"
ACCELERATION_MULTIPLIER = 3  # PVPManager.AccelerationPillageMultiplier


def _list(value):
    return value if isinstance(value, list) else [] if value is None else [value]


def _reference_type(item):
    values = item.get("stateMachineValues")
    return values.get("-referenceType") if isinstance(values, dict) else None


def is_pillageable(item):
    """GameSettingsInit.getPillageType."""
    for kind in _list(game_settings['settings']['pillageTypes']['type']):
        if kind.get("-code") and kind["-code"] == item.get("-code"):
            return True
        if kind.get("-referenceType") and kind["-referenceType"] == _reference_type(item):
            return True
        if kind.get("-type") and kind.get("-subtype") and \
                (kind["-type"], kind["-subtype"]) == (item.get("-type"), item.get("-subtype")):
            return True
    return False


def _rectangle(position, width, height):
    """(x, y, width, height), None for a position that is none (a broken save)."""
    try:
        x, y = [int(float(part)) for part in str(position).split(",")[:2]]
    except (ValueError, OverflowError):
        return None
    return x, y, int(width), int(height)


def object_rectangle(world_object, item):
    return _rectangle(world_object.get("position"), item.get("sizeX", 1), item.get("sizeY", 1))


def overlap(a, b):
    """TileUtil.tileOverlapCheck of two (x, y, width, height)."""
    return min(a[0] + a[2], b[0] + b[2]) > max(a[0], b[0]) and min(a[1] + a[3], b[1] + b[3]) > max(a[1], b[1])


def areas(invaders):
    """The squares the invaders hold."""
    found = []
    for key, invader in invaders.items():
        if key != "pve" and isinstance(invader, dict) and invader.get("status") == STATUS_OCCUPIED:
            size = invader.get("size") or game_settings['settings']['gamesettings']["-PVPInvasionAreaSize"]
            area = _rectangle(invader.get("pos"), size, size)
            if area:
                found.append(area)
    return found


def _invaders():
    return session['user_object'].get("pvp", {}).get("invaders") or {}


def energy_multiplier(world_object, item):
    """What the energy of work on this object of the player's own island is multiplied by."""
    held = areas(_invaders())
    rectangle = object_rectangle(world_object, item) if held and is_pillageable(item) else None
    if rectangle and any(overlap(rectangle, area) for area in held):
        return int(game_settings['settings']['gamesettings'].get("-PVPActionPenaltyEnergyMult", 2))
    return 1


def _acceleration_center_runs(world_object, item, now):
    """BehaviorStateMachine.currentStateName is the machine's activatedState. The save has the state of the last
    click, the states that follow by themselves are gone through here."""
    from state_machine import parse_duration
    machine = lookup_state_machine(ACCELERATION_MACHINE, item["stateMachineValues"].get("define", []))
    states = {state["-stateName"]: state for state in machine["state"]}
    state = states.get(str(world_object.get("state", 0)))
    started = (world_object.get("lastUpdated") or 0) / 1000
    while state and "-autoNext" in state and started + parse_duration(state.get("-duration", "0")) <= now:
        started += parse_duration(state.get("-duration", "0"))
        state = states.get(state["-autoNext"])
    return bool(state) and state["-stateName"] == machine["-activatedState"] \
        and bool(world_object.get("referenceItem"))


def is_built(world_object, item):
    machine = lookup_state_machine(item["stateMachineValues"]["-stateMachineName"],
                                   item["stateMachineValues"].get("define", []))
    return int(world_object.get("state") or 0) >= int(machine.get("-builtState", 0))


def repel_multiplier(now=None):
    now = time.time() if now is None else now
    acceleration, decorations = 1, 0
    for world_object in session['user_object']["userInfo"]["world"]["objects"]:
        try:
            item = lookup_item_by_name(world_object["itemName"])
        except ValueError:
            continue
        if (item.get("stateMachineValues") or {}).get("-stateMachineName") == ACCELERATION_MACHINE:
            if _acceleration_center_runs(world_object, item, now):
                acceleration = ACCELERATION_MULTIPLIER
        for effect in _list((item.get("decoration") or {}).get("effect")):
            if effect.get("-effect") == "repelPayout" and is_built(world_object, item):
                decorations += int(effect["-amountNormal"].split(",")[0]) - 1
    return acceleration + decorations


def repelled(uid, meta):
    """The player has beaten the invaders in battle."""
    from state_machine import do_state_rewards
    if _invaders().pop("u" + str(uid), None) is None:
        print("No invasion of", uid, "to repel")
        return
    [reward] = [r for r in _list(game_settings['settings']['pvpRewards']['reward']) if r["-name"] == "manualDefend"]
    multiplier = repel_multiplier()
    do_state_rewards({key: str(int(value) * multiplier) for key, value in reward.items() if key != "-name"}, None, meta)


def complete_social_repel(uid):
    """TCompleteSocialRepel: the helpers' crew of the invasion is full."""
    invasion = _invaders().get("u" + str(uid))
    template = next(t for t in game_settings['settings']['crewTemplates']['crewTemplate']
                    if t['-crew'] == "PVPFriendAssist" and '-experiment' not in t)
    if invasion and len([h for h in invasion.get("hIDs") or [] if h is not None]) >= len(template["position"]):
        del _invaders()["u" + str(uid)]
    else:
        print("WARNING: no full crew against the invasion of", uid)
    return {"errorType": 0, "userId": 1, "metadata": {"newPVE": 0}, "data": []}
