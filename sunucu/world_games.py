"""World Games (the "Battle Games"): 17 daily quests that give gold medals, a stadium that exchanges the medals for
gold units, and a bowl (WGS2) for those who took part.

Everything here is off unless the server runs with --worldgames (init_settings.worldgames). With the flag off nothing
of this module touches a save.

How the client runs it (ZGame.109338.swf; the server only stores what the client did):
- The quests QWG001..QWG017 need level 15 and the experiment empire_battlegames_master == 3 (questSettings). Each
  gives one gold medal (item WGM). In 2012 each was open for one day. The dates in our questSettings are open until
  2032, so the quest engine would start all 17 at once; here they are gated and the quest of the day is started on
  login.
- The stadium World_Games_Stadium1 (WGS1) is not buyable and not placeable, and no quest gives it: the client only
  looks for it on the island (WorldGamesManager.getBuildingByCode, IslandWorld.loadObjects). The server has to place
  it, in state 1 ("constructed", WorldGamesDialog) on the water (canBuildOn W), as event_buildings does for its
  buildings.
- Which day it is comes from the dates of <worldGames><requiredDate overrideKey="WORLD_GAMES_DATE_RANGE">. The client
  lets the server override such a range per player: the login answer carries DATE_RANGE_OVERRIDES, a JSON string
  {"WORLD_GAMES_DATE_RANGE": {"start": "MM/DD/YYYY", "end": "MM/DD/YYYY"}} (ZRTManager.init, addDateRange,
  isValidDateFormat; ZGameTimeUtil.overrideTime). WorldGamesPopUp.initState turns the whole days left
  (int(timeRemaining / 86400)) into the day's quest: 18 days left is QWG001 ... 2 days left is QWG017; with 19 or
  more days left the window would read a missing quest name, so the range must not be longer than RUN_DAYS = 19
  days. With the range start..start + 19 days, day 0 is QWG001 and day 16 is QWG017. The last 2 days (fewer than 2
  days left) the window is PU_WorldGamesFinalDialog.swf.
- The window (WorldGamesPopUp, PU_WorldGamesMain.swf) offers 3 exchanges, 5 gold medals each: UB90 (Golden Horten
  Bomber), UN13 (Gold Bull Tank), UT94 (Golden Varun Submarine) (WorldGamesDialogState.<cinit>, onghbClicked,
  ongbtClicked, ongvsClicked). It takes the 5 medals from its inventory right away (removeInventoryItem) and
  sends TExchangeWorldGamesRewards: performAction step ExchangeWorldGamesRewards, third parameter {code}. When the
  answer (data) has an "item" object {code: count} the client adds each to its inventory (addToInventory) and opens
  WorldGamesRewardPopUp. The server takes the same 5 medals and adds the same unit.
- When the range has run out, clicking the stadium (WorldGamesPopUp.display) or the open window (onTimer) sends
  TGiftBuilding: performAction step GiftBuilding, third parameter {code: "WGS2"}. The answer's "item" {"WGS2": n}:
  n > 0 puts the bowl into the client's inventory and shows Speech_WorldGames_03 ("you proved worthy to keep the
  Battle Games Bowl"), otherwise Speech_WorldGames_04 ("better luck next time"). TGiftBuilding.onComplete also spends
  5 medals for a Gold Bull Tank, then 5 for a Golden Varun Submarine, then 5 for a Golden Horten Bomber, each only if
  the medals are still at least 5, whenever the answer has an item and the request had a code: the server does the
  same. The client then clears the stadium itself (clickNextStateClientUpdateOnly); the server removes it.
  A GiftBuilding without code (WorldGamesPopUp.onTimer sends it once a day in the last 2 days, DUMMYTXN) changes
  nothing on the client, so nothing here.
- If the games ended while the player was away, the login answer's player.worldGamesOver (read in Player.preLoadObject)
  makes ZGame.showWorldGamesSpeech show Speech_WorldGames_03 (1) or _04 (2) at once. The server then ends the games
  at login as well (same rules as the GiftBuilding answer) and clears worldGamesOver on the next login, as the client
  never resets it.

Not verified (not visible in the client): the rule of the real server for who gets the bowl. The text says a gold
medal was won; here: at least one QWG quest done (or medals in the inventory). Leftover medals (fewer than 5) stay in
the inventory; the text says they "expire", the client does not remove them.

Missing assets:
- PU_WorldGamesFinalDialog.swf (the window in the last 2 days, or after QWG017 is done): the client's
  WorldGamesPopUp.initDialog is the same code for both swfs and the days-left-below-3 state (ACTIVESTATE 2) only uses
  what PU_WorldGamesMain.swf has (it is the state of a finished daily quest there), so empires-server.py serves the
  main window instead (ASSET_STAND_INS). The final window's own buttons (ok_btn1 -> GIFTBUILDING) are not there:
  the bowl comes by clicking the stadium after the end date. A loader that fails (SWFPopUp.onLoadFail) only logs and
  the pushed popup stays on the screen's window list without ever being shown, so a stand-in is needed.
- PU_WorldGamesPopup.swf (WorldGamesRewardPopUp, "A Gold Bull Tank is now yours"): no swf in the assets has the
  fields initDialog reads on screen_mc (exit_bt, title_tf, generic_tf, unitName_tf, icon, share_bt), so there is no safe
  stand-in. The popup is created for every key of the answer's "item"; with the swf missing it would never load and
  (WindowManager.push disables the other windows' mouse while it is in the list) probably freeze the exchange window.
  Therefore the answer carries no "item" while the swf is missing: the server has taken the medals and added the
  unit, the client shows 5 medals fewer and no unit until the page is reloaded (F5). With the swf in the assets the
  answer carries the item and the client works as in 2012. Not tried in the game.
"""
import datetime
import json
import os

from flask import session

import init_settings as settings
import quest_engine
from game_settings import lookup_item_by_code
from megaseries import water_spot
from quest_engine import new_quest_with_sequels

EXPERIMENTS = {"empire_battlegames_master": 3}  # activateExperimentNeeded / activateExperimentVariants of QWG001..17
MIN_LEVEL = 15  # <requires type="level" count="15"/>
QUESTS = ["QWG%03d" % i for i in range(1, 18)]
RUN_DAYS = 19  # 17 quest days + the last 2 days (fewer than 2 days left)
DATE_KEY = "WORLD_GAMES_DATE_RANGE"  # <worldGames><requiredDate overrideKey=...>
OVERRIDES_KEY = "DATE_RANGE_OVERRIDES"  # ZRTManager.m_overridesKey
STADIUM = "WGS1"  # WorldGamesManager.BUILDING_CODE
BOWL = "WGS2"  # TGiftBuilding: the gift
MEDAL = "WGM"  # WorldGamesPopUp.WORLDGAMES_GOLDMEDAL
EXCHANGE_COST = 5  # medals; pushbyte 5 in WorldGamesPopUp.ongbtClicked and TGiftBuilding.onComplete
REWARD_UNITS = ["UN13", "UT94", "UB90"]  # TGiftBuilding.onComplete order: BULL_TANK, VARUN_SUBMARINE, HORTEN_BOMBER
CONSTRUCTED = "1"  # WorldGamesStadiumStateMachine: "constructed", the state that opens the window
STEPS = ("ExchangeWorldGamesRewards", "GiftBuilding")
REWARD_POPUP = os.path.join("assets", "sol_assets_octdict", "assets", "displays", "dialogs", "PU_WorldGamesPopup.swf")

# the quests of the games are started by this module only (matches_requirement skips gated quests)
quest_engine.gated_quests.update(QUESTS)


def _today():
    """The day as the client counts it: ZGameTimeUtil takes the dates as Date.UTC, so days start at 00:00 UTC."""
    return datetime.datetime.now(datetime.timezone.utc).date()


def _client_date(day):
    return day.strftime("%m/%d/%Y")  # ZRTManager.isValidDateFormat only takes this zero padded form


def _player(user=None):
    return (user if user is not None else session['user_object'])["userInfo"]["player"]


def _items(user=None):
    return _player(user)["inventory"]["items"]


def _state(user):
    state = _player(user).get("worldGames")
    if not isinstance(state, dict):
        state = _player(user)["worldGames"] = {"start": None, "done": False, "speech": False}
    return state


def _end(start):
    return start + datetime.timedelta(days=RUN_DAYS)


def _over(user):
    """Whether the games have ended by the server's date, give or take a day of the client's clock. The client sends
    TGiftBuilding when its own date check (ZGameTimeUtil.getDateStatus on GlobalEngine.getTimer) says the range has
    run out; a client whose clock is off (Ruffle starts serverTime at 0) sent it on the first day and the server ended
    the games for good. Refused here, the games end at the next login after the end date (update_world_games)."""
    start = _state(user).get("start")
    return bool(start) and _today() >= _end(datetime.date.fromisoformat(start)) - datetime.timedelta(days=1)


def _stadiums(world):
    name = lookup_item_by_code(STADIUM)["-name"]
    return [o for o in world.get("objects", []) if o.get("itemName") == name]


def _place_stadium(world):
    if _stadiums(world):
        return True
    item = lookup_item_by_code(STADIUM)
    spot = water_spot(world, max(int(item.get("sizeX", 3)), int(item.get("sizeY", 3)), 3))
    if spot is None:
        print("No water spot for the World Games stadium")
        return False
    world["globalObjectId"] += 1
    world["objects"].append({"id": world["globalObjectId"], "itemName": item["-name"],
                             "position": "%d,%d,0" % spot, "referenceItem": None, "state": CONSTRUCTED})
    print("World Games stadium placed at", spot)
    return True


def reward_popup_available():
    """WorldGamesRewardPopUp loads PU_WorldGamesPopup.swf; without it the popup never opens (see the docstring)."""
    from save_engine import base_path  # the program's folder: the repository, or the installed exe's folder
    return os.path.exists(os.path.join(base_path(), REWARD_POPUP))


def _take_medals(items, count=EXCHANGE_COST):
    items[MEDAL] -= count
    if items[MEDAL] <= 0:
        del items[MEDAL]


def _won_a_medal(items):
    return items.get(MEDAL, 0) > 0 or any(q["name"] in QUESTS and q["complete"] for q in session['quests'])


def end_games(user, from_client):
    """The games are over: spend the medals like TGiftBuilding.onComplete, give the bowl to those who took part, take
    the stadium away. Returns the bowl count of the answer (1 or 0)."""
    items = _items(user)
    bowl = 1 if _won_a_medal(items) else 0
    for unit in REWARD_UNITS:
        if items.get(MEDAL, 0) >= EXCHANGE_COST:
            _take_medals(items)
            items[unit] = items.get(unit, 0) + 1
    if bowl:
        items[BOWL] = items.get(BOWL, 0) + 1
    world = user["userInfo"]["world"]
    for stadium in _stadiums(world):
        world["objects"].remove(stadium)
    for quest in session['quests']:
        if quest["name"] in QUESTS and not quest["complete"]:
            quest["expired"] = True
    state = _state(user)
    state["done"] = True
    if not from_client:  # the client shows the speech itself when it sent the request
        _player(user)["worldGamesOver"] = 1 if bowl else 2
        state["speech"] = True
    print("World Games over, bowl:", bowl)
    return bowl


def update_world_games(user, new_quests, meta):
    """On login: the experiment, the stadium, the date range and the quest of the day; the end of the games."""
    if not settings.worldgames:
        return
    user.setdefault("experiments", {}).update(EXPERIMENTS)
    state = _state(user)
    if state.get("speech"):  # worldGamesOver went out with the last login, the client never resets it
        _player(user)["worldGamesOver"] = 0
        state["speech"] = False
    if state.get("done") or _player(user).get("level", 0) < MIN_LEVEL:
        return
    today = _today()
    if not state.get("start"):
        state["start"] = today.isoformat()
        print("World Games start", state["start"])
    start = datetime.date.fromisoformat(state["start"])
    if today >= _end(start):
        end_games(user, False)
        return
    user[OVERRIDES_KEY] = json.dumps({DATE_KEY: {"start": _client_date(start), "end": _client_date(_end(start))}})
    _place_stadium(user["userInfo"]["world"])
    day = (today - start).days
    if day < len(QUESTS):
        for quest in session['quests']:  # the days before are over
            if quest["name"] in QUESTS[:day] and not quest["complete"]:
                quest["expired"] = True
        new_quest_with_sequels(QUESTS[day], new_quests, meta, force=True)


def action_response(step, object_id, params, meta):
    """performAction steps of the games; its parameter (empires-server.first_param) is {code}, or null for the daily sync."""
    data = {"id": object_id}
    response = {"errorType": 0, "userId": 1, "metadata": meta, "data": data}
    user = session['user_object']
    code = (params or {}).get("code")
    if step == "ExchangeWorldGamesRewards":
        items = _items(user)
        if code not in REWARD_UNITS or items.get(MEDAL, 0) < EXCHANGE_COST:
            print("Ignoring the exchange of", code, ": medals", items.get(MEDAL, 0))
            return response
        _take_medals(items)
        items[code] = items.get(code, 0) + 1
        if reward_popup_available():
            data["item"] = {code: 1}
        print("World Games exchange", code)
    elif code == BOWL and not (_player(user).get("worldGames") or {}).get("done") and _over(user):
        data["item"] = {BOWL: end_games(user, True)}
    else:
        print("Ignoring GiftBuilding", code)
    return response
