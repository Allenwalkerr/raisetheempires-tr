"""The leaderboards behind the trophy button (Leaderboards.swf, LeaderboardManager and Leaderboard of the client).

The boards are the game's own <leaderboards>. The client counts the points of the player itself while the game is
open, from the same events, and takes the server's numbers at login (initUser.leaderboards) and each time the window
is opened (UserService.getLeaderboards): {board id: [{"zid", "value"}, ...]}, the highest first. It shows itself and
its neighbors only and leaves out others with 0. The rewards already taken are bits of world.leaderboard[board id].

The points are kept in session["leaderboards"], {board id: points}. The other save games on this computer take part
with their own points. The allies of the game itself (Natalie, The Devs...) have none, so they get a fixed score that
goes with their level: at the highest level of the game it is 60 to 100 percent of the score of the gold reward (or, on a
board without rewards, of the last island or wave). That rule is ours; what they really had is not known.

The dates of the boards are over or far away, so a board does not end and each reward is given once. The window holds
fewer boards than there are, so the timed ones take turns by the week (hidden_boards).
"""
import re
import time
import zlib

from flask import g, session

from game_settings import game_settings
from quest_engine import do_rewards
import init_settings as settings

FAKE_PLAYERS = ("-1", "-2")  # Player.FAKE_PLAYER_ID, SURVIVAL_MODE_ALY_ID: Leaderboard.isPlayerValid refuses them
VARIANT = 2  # LeaderboardManager.LEADERBOARDS_EXPERIMENT_ACTIVE
REWARD_SHIFT = 28  # LeaderboardManager.REWARD_MASK: bit 28 is the first reward of the board
# the Domination score is not kept on this server, so nobody could ever get a point
NOT_PLAYABLE = ("dominationScoreGained",)
TABS = 9  # LeaderboardScreen.tabs
CAMPAIGN_TYPES = ("campaign", "campaign2")
SURVIVAL_SETS = {"survival3": "set3"}  # SurvivalModeManager.SET_NAME_3


def _list(value):
    return value if isinstance(value, list) else [] if value is None else [value]


def _board_id(board):
    """LeaderboardManager.calcID"""
    return board["-type"] + ("-" + board["-id"] if "-id" in board else "")


BOARDS = {_board_id(board): board for board in _list(game_settings['settings']['leaderboards']['leaderboard'])
          if board["-type"] not in NOT_PLAYABLE}
MAX_LEVEL = max(int(level["-num"]) for level in game_settings['settings']['levels']['level'])
ISLANDS = {}  # {map code: (board type, [globalIslandIndex of its islands])}
for _item in game_settings['settings']['items']['item']:
    if _item.get("-type") == "IslandGroup" and _item.get("-leaderboardId") in CAMPAIGN_TYPES:
        ISLANDS[_item["-code"]] = (_item["-leaderboardId"],
                                   [int(island["-globalIslandIndex"]) for island in _list(_item.get("island"))])


def rewards(board):
    return _list((board.get("participation") or {}).get("reward"))


def _scores():
    return session.setdefault("leaderboards", {})


def _number(value):
    return int(value) if isinstance(value, (int, float)) and value > 0 else 0


def add_points(board_type, points=1, metric=None):
    """Leaderboard.updateValue on the boards of this type; `metric` is the resource of a resource board."""
    if not settings.leaderboards or points <= 0:
        return
    for board_id, board in BOARDS.items():
        if board["-type"] == board_type and (metric is None or metric in board.get("metric", metric).split(",")):
            _scores()[board_id] = _number(_scores().get(board_id)) + int(points)


def survival_won(wave):
    """LeaderboardManager.updateSurvival: the highest wave won counts. The server plays set3 only."""
    if settings.leaderboards:
        _scores()["survival3"] = max(_number(_scores().get("survival3")), int(wave))


def totals():
    """What count_changes compares: taken before each call of the game."""
    info = session.get("user_object", {}).get("userInfo")
    if not settings.leaderboards or not info:
        return None
    player = info["player"]
    g.rewarded_coins = 0  # quest_engine.do_rewards adds to it
    return {"xp": player.get("xp", 0), "infamy": player.get("socialXpBad", 0),
            "elementZConsumed": (player.get("mana") or {}).get("value", 0),
            "resources": dict(info["world"].get("resources") or {})}


def count_changes(before):
    """The client counts each change of the player's experience, black hearts, Element Z and resources, wherever it
    comes from. So does this, from the difference one call of the game made."""
    rewarded = g.get("rewarded_coins", 0)
    after = totals()
    if before is None or after is None:
        return
    # a reward in the same call (the quest a purchase completes) does not make less of what was spent
    after["resources"]["coins"] = after["resources"].get("coins", 0) - rewarded
    add_points("xp", after["xp"] - before["xp"])
    add_points("infamy", after["infamy"] - before["infamy"])
    add_points("elementZConsumed", before["elementZConsumed"] - after["elementZConsumed"])  # used, not won
    for resource, amount in before["resources"].items():
        add_points("resource", amount - after["resources"].get(resource, amount), resource)  # spent, not won


def campaign_score(save, board_type):
    """The globalIslandIndex of the last island won (LeaderboardManager.onCampaignBattleWon)."""
    campaign = save["user_object"]["userInfo"]["world"].get("campaign")
    active = campaign.get("active") if isinstance(campaign, dict) else None
    best = 0
    # a broken save of another player must not stop the login of this one
    for code, state in active.items() if isinstance(active, dict) else ():
        map_type, islands = ISLANDS.get(code, (None, []))
        status = _number(state.get("status")) if isinstance(state, dict) else 0
        won = min(status >> 20, len(islands))  # the island to play next, see set_active_island
        if map_type == board_type and won > 0:
            best = max(best, islands[won - 1])
    return best


def save_score(save, board_id):
    board_type = BOARDS[board_id]["-type"]
    if board_type in CAMPAIGN_TYPES:
        return campaign_score(save, board_type)
    scores = save.get("leaderboards")
    return _number(scores.get(board_id)) if isinstance(scores, dict) else 0


def ally_score(uid, level, board_id):
    board = BOARDS[board_id]
    if int(level) < int(board.get("requiredLevel", 0)):
        return 0
    if rewards(board):
        top = max(int(reward["-value"]) for reward in rewards(board))
    elif board["-type"] in CAMPAIGN_TYPES:
        top = max(index for map_type, islands in ISLANDS.values() if map_type == board["-type"] for index in islands)
    else:
        [waves] = [s["wave"] for s in game_settings['settings']['survivalModeSets']['set']
                   if s["-name"] == SURVIVAL_SETS[board["-type"]]]
        top = max(int(wave["-index"]) for wave in waves)
    # 60 to 100 percent, always the same for this ally on this board, so that they are not all equal
    share = 60 + zlib.crc32(("%s/%s" % (uid, board_id)).encode()) % 41
    return top * share * min(max(int(level), 0), MAX_LEVEL) // (100 * MAX_LEVEL)


def results(saves, board_ids=None):
    """{board id: [{"zid", "value"}]}. Leaderboard.addResults looks each zid up among the player and the neighbors,
    keeps the order it gets and needs every zid once."""
    user = session["user_object"]
    own = str(user["userInfo"]["player"]["uid"])
    others = {str(save["user_object"]["userInfo"]["player"]["uid"]): save for save in saves}
    levels = {str(neighbor["uid"]): neighbor["level"] for neighbor in user.get("neighbors") or []}
    for uid in (own, *FAKE_PLAYERS):
        levels.pop(uid, None)
    answer = {}
    for board_id in BOARDS if board_ids is None else [i for i in board_ids if i in BOARDS]:
        scores = {uid: save_score(others[uid], board_id) if uid in others else ally_score(uid, level, board_id)
                  for uid, level in levels.items()}
        entries = [{"zid": uid, "value": value} for uid, value in scores.items() if value > 0]
        entries.append({"zid": own, "value": save_score(session, board_id)})
        answer[board_id] = sorted(entries, key=lambda entry: -entry["value"])
    return answer


def update_leaderboards(user):
    """On login."""
    user["leaderboardsVariant"] = VARIANT if settings.leaderboards else 0
    if settings.leaderboards and not isinstance(user["userInfo"]["world"].get("leaderboard"), dict):
        user["userInfo"]["world"]["leaderboard"] = {}


def _response(data, meta=None):
    return {"errorType": 0, "userId": 1, "metadata": meta or {"newPVE": 0}, "data": data}


def get_response(params, saves):
    return _response(results(saves, (params or {}).get("ids")) if settings.leaderboards else {})


def collect_response(params):
    """TCollectLeaderBoard {id, index, cr}: the client has given itself the reward (Board.doCollectReward). `buying`
    is never sent with a price: Board.calculateCost is 0."""
    board_id, index = params.get("id"), int(params.get("index", -1))
    offered = rewards(BOARDS[board_id]) if settings.leaderboards and board_id in BOARDS else []
    if not 0 <= index < len(offered):
        print("Leaderboard reward does not exist:", board_id, index)
        return _response([])
    taken = session["user_object"]["userInfo"]["world"].setdefault("leaderboard", {})
    bit = 1 << (REWARD_SHIFT + index)
    if int(taken.get(board_id, 0)) & bit or save_score(session, board_id) < int(offered[index]["-value"]):
        print("Leaderboard reward taken before or not earned:", board_id, index)
        return _response([])
    taken[board_id] = int(taken.get(board_id, 0)) | bit
    meta = {"newPVE": 0}
    do_rewards("Leaderboard", offered[index], meta)
    return _response([], meta)


def hidden_boards(now=None):
    """The window has 9 tabs (LeaderboardScreen.tabs) and breaks when there are more boards. The boards without dates
    are always there; of the timed ones each week (UTC, from Monday) leaves out the next few in turn. Their points go
    on counting."""
    timed = [board_id for board_id, board in BOARDS.items() if "requiredDate" in board]
    too_many = len(BOARDS) - TABS
    if too_many <= 0:
        return []
    week = int(((time.time() if now is None else now) + 3 * 24 * 3600) // (7 * 24 * 3600))  # 1970-01-01: a Thursday
    first = week * too_many
    return [timed[(first + i) % len(timed)] for i in range(too_many)]


def patch_settings_xml(xml, now=None):
    """The client makes a tab for each board of gameSettings.xml: leave out the ones it should not show."""
    hidden = hidden_boards(now)

    def keep(match):
        attributes = dict(re.findall(r'(\w+)="([^"]*)"', match.group(1)))
        board = {"-" + name: value for name, value in attributes.items()}
        return "" if board.get("-type") in NOT_PLAYABLE or _board_id(board) in hidden else match.group(0)
    return re.sub(r'<leaderboard\b([^>]*\btype="[^"]*"[^>]*)>.*?</leaderboard>', keep, xml, flags=re.S)
