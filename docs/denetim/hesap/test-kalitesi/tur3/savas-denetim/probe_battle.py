import sys
sys.path.insert(0, '<REPO>'); sys.path.insert(0, '<REPO>/test')
import pytest
from flask import session
import battle_engine
import battle_turn_test as T

class MP:
    def __init__(self): self.undo=[]
    def setattr(self, obj, name, val):
        self.undo.append((obj,name,getattr(obj,name))); setattr(obj,name,val)
    def restore(self):
        for o,n,v in reversed(self.undo): setattr(o,n,v)
        self.undo=[]

mp=MP()
with T.app.test_request_context():
    # probe 1: shield 5 on enemy, +25% research, tiny damage left
    user = T.setup(mp, ["U01"], ["U04"])
    user["userInfo"]["world"]["research"] = {"U01": ["XD01"]}
    mp.setattr(battle_engine, "get_unit_attack_strength", lambda unit, ally, params=None: 34 if ally else 11)
    battle_engine.init_battle(T.PARAMS)
    session["battle"][1][0] = 9
    session["battle"][2].append((T.item("N06"), ("enemy", None), 5))
    T.fixed_rolls(mp, 0.9)
    r = battle_engine.battle_complete_response(dict(T.PARAMS, id=[0, 0]))["data"]
    print("probe1 server enemy left", r["es"], "damage", 9 - r["es"])
    # the test's client model
    print("probe1 test model damage", T.client_damage("U01","U04",9,0.9, attacker_research=["XD01"], damage_bonus=-5) if False else "n/a (model uses real strengths)")
    mp.restore()
    # probe 2: DoT on a shielded player unit
    user = T.setup(mp, ["U01"], ["U04"])
    battle_engine.init_battle(T.PARAMS)
    session["battle"][2].append((T.item("N75"), ("ally", 0), 9999999))
    session["battle"][2].append((T.item("N65"), ("ally", 0), 5))
    T.fixed_rolls(mp, 0.9)
    before = session["battle"][0][0]
    r = battle_engine.battle_complete_response(dict(T.PARAMS, id=[0, 0]))["data"]
    print("probe2 player before", before, "after attack+dot", session["battle"][0][0] if session["battle"] else None,
          "shield kept", any(c.get("consumable",{}).get("-givesAbility")=="shield" for c,_,_ in session["battle"][2]))
    mp.restore()
