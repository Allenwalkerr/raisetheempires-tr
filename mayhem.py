"""Raven Mayhem: the attack on the Parliament (CA2) and the Anti-Missile Station (AMS) that stops it.

How the client runs it (ZGame.109338.swf; the server only stores what the client did):
- MayhemManager.init reads player.mayhemEvents (a plain object) and runs only with the experiment
  empire_buildable_mayhem_master at exactly 3. A first attack starts 10 s after login when the MOTD
  motd_RavenMayhem was seen (its image is missing, so the seen flag is set here), no "DramaStarted" key and no
  running attack is in mayhemEvents, and the Parliament is fully crewed.
- First attack: the Parliament goes to the glancingBlow state of its current state (performAction
  setBuildingStateGlancingBlow), then TStartMayhemEvent(eventKey "IslandMayhemBuildAMS", endTime = now + 4 days);
  the client keeps {endTime} in mayhemEvents[eventKey] and shows a clock. Quests QAMS1 (gives the AMS),
  QMLS1 (repair, build the AMS, avert the attack) and QMLS3 -> QMLS2 (rebuild) follow from the XML.
- When the clock runs out: with the AMS built the attack is averted (TStopMayhemEvent(key, true), then
  resetParliament: back to builtState); without it the Parliament takes a direct hit (directHit state,
  mayhemEvents.PARLIAMENT_DESTROYED = true, TStopMayhemEvent(key, false)). After the 7 day rebuild the client
  sends resetParliament and resetParliamentDestroyed. After a stop the client expires QMLS1, after a reset of a
  destroyed Parliament QMLS2 (WorldService.expireAQuest).
The client never writes "DramaStarted"; it is set here on the start so the attack does not come again.

Not tried in the game yet: it is off unless the server runs with --mayhem (init_settings.mayhem).
"""
import time

from flask import session

import init_settings as settings
from game_settings import lookup_item_by_name, lookup_state_machine
from quest_engine import handle_quest_progress, handle_world_state_change, progress_action, \
    progress_parameter_equals, all_lambda
from state_machine import lookup_state

EXPERIMENTS = {"empire_buildable_mayhem_master": 3}  # MayhemManager.init: getExperimentVariant(...) == 3
SEEN_FLAG = "motd_RavenMayhem"
FIRST_ATTACK = "IslandMayhemBuildAMS"  # MayhemManager.FIRST_ATTACK
DESTROYED = "PARLIAMENT_DESTROYED"  # MayhemManager.isParliamentDestroyed
DRAMA_STARTED = "DramaStarted"
PARLIAMENT = "CA2"
STEPS = ("setBuildingStateGlancingBlow", "setBuildingStateDirectHit", "resetParliament", "fixParliamentTimeWarpBug")


def _player():
    return session['user_object']["userInfo"]["player"]


def events(player=None):
    player = player if player is not None else _player()
    if not isinstance(player.get("mayhemEvents"), dict):
        player["mayhemEvents"] = {}
    return player["mayhemEvents"]


def update_mayhem(user):
    """On login. The client reads player.mayhemEvents; saves of earlier versions carry a null m_mayhemEvents."""
    player = user["userInfo"]["player"]
    old = player.pop("m_mayhemEvents", None)
    if not isinstance(player.get("mayhemEvents"), dict):
        player["mayhemEvents"] = old if isinstance(old, dict) else {}
    if settings.mayhem:
        user.setdefault("experiments", {}).update(EXPERIMENTS)
        player.setdefault("seenFlags", {})[SEEN_FLAG] = max(1, int(player["seenFlags"].get(SEEN_FLAG, 0) or 0))


def _response(meta=None):
    return {"errorType": 0, "userId": 1, "metadata": meta if meta is not None else {"newPVE": 0}, "data": []}


def start_response(event_key, end_time):
    """TStartMayhemEvent(eventKey, endTime: the end in seconds, as a string)."""
    mayhem_events = events()
    mayhem_events[str(event_key)] = {"endTime": int(float(end_time))}
    mayhem_events[DRAMA_STARTED] = True
    return _response()


def stop_response(event_key, averted):
    """TStopMayhemEvent(eventKey, averted). Averted: the QMLS1 task attackAverted of the Parliament is done."""
    events().pop(str(event_key), None)
    meta = {"newPVE": 0}
    if averted:
        handle_quest_progress(meta, all_lambda(progress_action("attackAverted"),
                                               progress_parameter_equals("_item", PARLIAMENT)))
    return _response(meta)


def reset_destroyed_response():
    """TResetParliamentDestroyed, after the rebuild: RebuildCrewDialogState.performExitActions sets
    isParliamentDestroyed = false."""
    events()[DESTROYED] = False
    return _response()


def _state_machine(world_object):
    item = lookup_item_by_name(world_object["itemName"])
    values = item['stateMachineValues']
    return lookup_state_machine(values['-stateMachineName'], values.get('define', [])), item


def _set_state(world_object, state_id, step, meta):
    """Like state_machine.click_next_state: the new state, its time, and the quests that count states (QAMS1 gives
    the AMS once the Parliament is in one of its damaged states)."""
    state_machine, item = _state_machine(world_object)
    previous = lookup_state(state_machine, world_object.get("state", 0), world_object, False)
    world_object["state"] = int(state_id)
    world_object["lastUpdated"] = time.time() * 1000
    new = lookup_state(state_machine, state_id, world_object, False)
    reference = world_object.get("referenceItem")
    handle_world_state_change(meta, new, state_machine, item, step, previous, reference, reference)


def action_response(step, object_id, extra, meta):
    """performAction steps of the attack. The third parameter of these is an object ({} or {parliamentDestroyed}),
    not the list the other steps send."""
    world_object = next((o for o in session['user_object']["userInfo"]["world"]["objects"] if o["id"] == object_id),
                        None)
    data = {"errorType": 0, "userId": 1, "metadata": meta, "data": {"id": object_id}}
    if world_object is None:
        print("WARNING: Object", object_id, "not found for", step + ". Ignoring.")
        return data
    if step in ("setBuildingStateGlancingBlow", "setBuildingStateDirectHit"):
        # AutoActionSetStateGlancingBlow / DirectHit: the state named by the current state's glancingBlow / directHit
        state = lookup_state(_state_machine(world_object)[0], world_object.get("state", 0), world_object, False)
        key = "-glancingBlow" if step == "setBuildingStateGlancingBlow" else "-directHit"
        if key in state:
            _set_state(world_object, state[key], step, meta)
        if step == "setBuildingStateDirectHit":
            events()[DESTROYED] = True
    elif step == "resetParliament":
        # MayhemManager.resetParliament: the state machine's builtState
        # (the destroyed flag is cleared by TResetParliamentDestroyed, RebuildCrewDialogState.performExitActions)
        _set_state(world_object, _state_machine(world_object)[0]["-builtState"], step, meta)
    elif step == "fixParliamentTimeWarpBug":
        events()[DESTROYED] = False
    print("Mayhem", step, "->", world_object.get("state"), repr(events()))
    return data
