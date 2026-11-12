"""PvP revive allies (PVPService.reviveAllies, TReviveAllies(count)).

ReviveAlliesManager.reviveAllies (offsets 220-259 and 377-400): count = reviveCount() (the dead allies, at most
m_maxRevivable), cash -= count * m_reviveCostPerAlly, and the client sends TReviveAllies(count). m_reviveCostPerAlly is
the <gamesettings reviveCostPerAlly> attribute, 2 if there is none (ReviveAlliesManager.<init>, getInt).
The client checks canBuyCash first, so the server only charges when the player has the cash.
"""
from flask import session

from game_settings import game_settings

DEFAULT_COST_PER_ALLY = 2  # ReviveAlliesManager.<init>


def revive_response(params):
    response = {"errorType": 0, "userId": 1, "metadata": {"newPVE": 0}, "data": []}
    try:
        count = int(params[0])
    except (IndexError, TypeError, ValueError):
        return response
    cost = count * int(game_settings['settings']['gamesettings'].get('-reviveCostPerAlly', DEFAULT_COST_PER_ALLY))
    player = session['user_object']["userInfo"]["player"]
    if count > 0 and player["cash"] >= cost:
        player["cash"] -= cost
    return response
