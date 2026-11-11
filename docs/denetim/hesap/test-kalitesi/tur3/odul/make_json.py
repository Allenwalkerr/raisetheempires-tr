"""Builds siniflandirma.json from baseline.jsonl (the harness result on the current code) and the reasons below."""
import json
import os
from collections import Counter

T = os.path.dirname(os.path.abspath(__file__))
EQ, LOG = "equivalent", "log-only"
R36 = ("damage is never 0 at the call: after the ceil, 'damage - ceil(upgrade_damage) == 0' adds 1 (a damage of 0 "
       "means an upgrade_damage of 0), and the XML has no negative damage modifier; so 'damage >= 0' and 'damage > 0' agree")
E = {
    "36": (EQ, R36 + ". The old line 136 may be either of the two calls now (doBattleRewards, doLossRewards): "
                     "both mutated, both survive"),
    "186": (EQ, "xp = 0 is always overwritten: all five hit types of <combatRewards> in the XML have a reward of "
                "type xp, and hit_type is one of them (another one is a KeyError first)"),
    "187": (EQ, "same as 186: xp = None is always overwritten before it is used"),
    "D32a": (EQ, "the client only branches on metadata.newPVE (PVPManager.onTransactionComplete: getproperty newPVE; "
                 "iffalse); a missing key is undefined, falsy like 0"),
}
for i in ["261", "263", "267", "270", "273", "274", "275", "276"]:
    E[i] = (LOG, "text of the print in doLossRewards; the resources are changed by other, unchanged expressions")
for i in ["264", "265", "266"]:
    E[i] = (LOG, "the coin amount inside the print of doLossRewards; the coins are added by a separate unchanged "
                 "expression (and the caller passes damage > 0)")
for i in ["268", "269"]:
    E[i] = (LOG, "the oil amount inside the print of doLossRewards; the oil is added by a separate unchanged expression")

rows = [json.loads(l) for l in open(os.path.join(T, "baseline.jsonl"), encoding="utf-8")]
out = {}
for r in rows:
    o = out.setdefault(r["id"], {"id": r["id"], "old": r["old"], "new": r["new"], "old_line": r["old_line"],
                                 "current_lines": [], "status_now": []})
    o["current_lines"].append(r["line"])
    o["status_now"].append(r["status"])
res = []
for i, o in out.items():
    o["class"], o["reason"] = E[i]
    o["killing_test"] = None
    res.append(o)
with open(os.path.join(T, "siniflandirma.json"), "w", encoding="utf-8") as f:
    json.dump(res, f, indent=1, ensure_ascii=False)
print(Counter(o["class"] for o in res), len(res))
