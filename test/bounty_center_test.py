import copy
import json
import os
import time

from flask import Flask, session

import bounty_center

app = Flask(__name__)
app.secret_key = 'test'

with open(os.path.join(os.path.dirname(__file__), "init_user.json")) as f:
    INIT_USER = json.load(f)

NOW = 1_800_000_000


def setup_session(monkeypatch, level=30, opponents=()):
    monkeypatch.setattr(bounty_center, "_now", lambda: NOW)
    monkeypatch.setattr(bounty_center.bot_empires, "get_saves", lambda: [
        {"user_object": {"userInfo": {"player": {"uid": uid, "level": lvl}}}} for uid, lvl in opponents])
    user = copy.deepcopy(INIT_USER)
    player = user["userInfo"]["player"]
    player["cash"] = 100
    player["level"] = level
    player["energy"] = 50
    player["lastEnergyCheck"] = time.time() - 1  # -1: an earlier clock read would floor to -1 energy
    player["inventory"] = {"items": {}}
    user["userInfo"]["world"]["resources"] = {"coins": 0, "energy": 50, "oil": 0, "wood": 0, "aluminum": 0,
                                              "copper": 0, "gold": 0, "iron": 0, "uranium": 0}
    user["experiments"] = {}
    session["user_object"] = user
    session["quests"] = []
    return user


def items(user):
    return user["userInfo"]["player"]["inventory"]["items"]


def test_energy_by_level(monkeypatch):
    with app.test_request_context():
        for level, energy in ((20, 6), (35, 6), (36, 8), (85, 10)):
            setup_session(monkeypatch, level=level)
            assert bounty_center.energy_required() == energy


def test_players_past_level_20_get_the_building_quest_once(monkeypatch):
    with app.test_request_context():
        user = setup_session(monkeypatch, level=85)
        new_quests = []
        bounty_center.update_bounty_center(user, new_quests, {})
        assert [q["name"] for q in new_quests] == ["QBCB_1a", "QBCB_1b"]
        assert items(user)["BCB"] == 1
        session["quests"][:] = new_quests
        again = []
        bounty_center.update_bounty_center(user, again, {})
        assert again == []


def test_activate_and_skip_cooling(monkeypatch):
    with app.test_request_context():
        user = setup_session(monkeypatch)
        response = bounty_center.action_response(bounty_center.STEP, 7, {"skipCooling": False}, {})
        assert response["data"] == {"id": 7}
        player = user["userInfo"]["player"]
        assert player["energy"] == 50 - 6 and player["cash"] == 100
        assert player["bountyCenter"]["lastActivated"] == NOW and bounty_center.is_active()
        monkeypatch.setattr(bounty_center, "_now", lambda: NOW + 3601)  # active for 1 hour, then cooling
        bounty_center.action_response(bounty_center.STEP, 7, {"skipCooling": True}, {})
        assert player["energy"] == 50 - 12 and player["cash"] == 100 - 12
        assert player["bountyCenter"]["lastActivated"] == NOW + 3601


def test_bonds_only_while_active_against_close_players(monkeypatch):
    with app.test_request_context():
        user = setup_session(monkeypatch, level=30, opponents=[(5, 20), (6, 19)])
        bounty_center.battle_won(5, {})
        assert "xk01" not in items(user)  # not activated
        bounty_center.action_response(bounty_center.STEP, 7, {}, {})
        bounty_center.battle_won(6, {})  # 11 levels below
        bounty_center.battle_won(9, {})  # unknown player
        assert "xk01" not in items(user)
        bounty_center.battle_won(5, {})
        assert items(user)["xk01"] == 1
        assert user["userInfo"]["player"]["bountyCenter"]["bountyBonds"] == 1
        # BountyCenterManager.activePeriod = 1 * 3600; isActive: now < lastActivated + activePeriod
        monkeypatch.setattr(bounty_center, "_now", lambda: NOW + 3599)
        bounty_center.battle_won(5, {})
        assert items(user)["xk01"] == 2  # still on in the last second
        monkeypatch.setattr(bounty_center, "_now", lambda: NOW + 3600)
        bounty_center.battle_won(5, {})
        assert items(user)["xk01"] == 2  # the hour is over


def test_bot_empires_pay_bonds(monkeypatch):
    with app.test_request_context():
        user = setup_session(monkeypatch, level=85)
        bounty_center.action_response(bounty_center.STEP, 7, {}, {})
        bounty_center.battle_won(bounty_center.bot_empires.FIRST_UID, {})  # the lowest bot: level 83
        assert items(user)["xk01"] == 1


def test_neighbors_pay_bonds(monkeypatch):
    """BountyCenterManager.calculateAndAwardPayout: an opponent that is no domination, stranger or PvP player is
    looked up in player.neighbors[uid].level (the allies/ islands of user_object["neighbors"]). Level 75 neighbor,
    player 80: 5 levels apart, within 10, so the payout (1 bond)."""
    with app.test_request_context():
        user = setup_session(monkeypatch, level=80)
        user["neighbors"] = [{"uid": 131, "level": 75}, {"uid": 111, "level": 6}]
        bounty_center.action_response(bounty_center.STEP, 7, {}, {})
        bounty_center.battle_won(111, {})  # 74 levels below
        assert "xk01" not in items(user)
        bounty_center.battle_won("131", {})
        assert items(user)["xk01"] == 1


HOUR = 3600


def activate(monkeypatch, at, skip=False):
    monkeypatch.setattr(bounty_center, "_now", lambda: at)
    return bounty_center.action_response(bounty_center.STEP, 7, {"skipCooling": skip}, {})


def test_no_activation_while_active_or_cooling_unless_skipping(monkeypatch):
    """BountyCenterPopup.selectMode: READY offers "activate" (skipCooling false), COOLING only "skip the cooling"
    (skipCooling true), ACTIVE closes the popup. BountyCenterManager.activePeriod is 1 * 3600, coolingDownPeriod 23 *
    3600 (variant 0), isCoolingPeriodExpired: now > lastActivated + activePeriod + coolingDownPeriod."""
    with app.test_request_context():
        user = setup_session(monkeypatch)
        player = user["userInfo"]["player"]
        activate(monkeypatch, NOW)
        assert player["energy"] == 44 and player["bountyCenter"]["lastActivated"] == NOW
        for at, skip in ((NOW + 60, False), (NOW + 60, True),  # active
                         (NOW + HOUR + 1, False), (NOW + 24 * HOUR - 1, False)):  # cooling, not skipped
            response = activate(monkeypatch, at, skip)
            assert response["errorType"] == 0 and response["data"] == {"id": 7}
            assert player["energy"] == 44 and player["cash"] == 100 and player["bountyCenter"]["lastActivated"] == NOW, at
        activate(monkeypatch, NOW + 24 * HOUR - 1, True)  # cooling, skipped: 12 cash and the energy
        assert player["energy"] == 38 and player["cash"] == 88
        assert player["bountyCenter"]["lastActivated"] == NOW + 24 * HOUR - 1


def test_activation_after_the_cooling(monkeypatch):
    """The client's cooling is over when now > lastActivated + 1h + 23h; the server allows it from there (a few
    seconds later, as the request takes time)."""
    with app.test_request_context():
        user = setup_session(monkeypatch)
        player = user["userInfo"]["player"]
        activate(monkeypatch, NOW)
        activate(monkeypatch, NOW + 24 * HOUR + 11)
        assert player["energy"] == 38 and player["cash"] == 100
        assert player["bountyCenter"]["lastActivated"] == NOW + 24 * HOUR + 11


def test_cooling_period_variants(monkeypatch):
    """BountyCenterManager.coolingDownPeriod: empire_bounty_cooldown_period 2 is 12 hours, 3 is 47, any other 23."""
    for variant, hours in ((2, 12), (3, 47), (0, 23), (1, 23)):
        with app.test_request_context():
            user = setup_session(monkeypatch)
            user["experiments"]["empire_bounty_cooldown_period"] = variant
            player = user["userInfo"]["player"]
            activate(monkeypatch, NOW)
            activate(monkeypatch, NOW + (1 + hours) * HOUR - 1)  # one second short of the end
            assert player["bountyCenter"]["lastActivated"] == NOW, variant
            activate(monkeypatch, NOW + (1 + hours) * HOUR + 11)
            assert player["bountyCenter"]["lastActivated"] == NOW + (1 + hours) * HOUR + 11, variant
