"""Builds siniflandirma.json and f2p.jsonl from narrow.json / full.json / fix.json / f2p_*.json (run from the worktree root)."""
import collections
import json
import os

D = "docs/denetim/hesap/test-kalitesi/tur3/savas"
narrow = json.load(open(f"{D}/narrow.json"))
full = json.load(open(f"{D}/full.json"))
fix = json.load(open(f"{D}/fix.json"))  # A36/A37 re-run on the right line (143, doLossRewards), the locator had taken 131

T = "test/battle_turn_test.py::"
CLS = {}


def put(ids, cls, reason, test=None):
    for i in ids.split():
        CLS[i] = {"class": cls, "reason": reason, "killing_test": test}


put("A34 G142", "killed-now", "full suite kills it (doBattleRewards for a glancing hit of 1 damage)", "test/battle_reward_test.py::test_a_glancing_hit_of_1_damage_pays_and_counts")
put("A37", "killed-now", "full suite kills it (loss loot of a 1 damage hit)", "test/battle_reward_test.py::test_an_enemy_hit_of_1_damage_that_destroys_a_unit_pays_the_loss_loot")
put("G4 G144", "killed-now", "full suite kills it (metadata/newPVE and battleDamage progress of a 1 damage hit)", "test/battle_reward_test.py::test_a_glancing_hit_of_1_damage_pays_and_counts")
put("G286", "killed-now", "full suite kills it (replay reward minimum)", "test/battle_reward_test.py::test_replaying_an_island_pays_its_rewards_times_the_replay_multiplier")
put("G292", "killed-now", "full suite kills it (a replay gives no items)", "test/battle_reward_test.py::test_replaying_an_island_gives_no_items")
put("G1050 G1051 G1054", "killed-now", "narrow tests kill it (TypeError at the replaying check)", T + "test_turns_follow_the_client")
put("A71 G864", "gone", "the chain lookup was rewritten to defender_types & set(chain.get('-great'/'-poor', '').split(',')) (get_combat_chain_grade); the text is not in the file. The same default 'XXXX' there would only matter for a unit of kind 'XXXX' (none).")
put("A45 A46 A291 A95 A96 G34 G129 G553 G1379", "log-only", "only the text of a print() changes")
put("A97", "log-only", "only the message of an Exception that is raised either way (the AI assign has no caster left)")
put("A36", "equivalent", "doLossRewards guard damage >= 0: damage is math.ceil(..) and +1 when it equals the research share, so it is always >= 1; the guard is always true either way (re-run on the right line 143)")
put("A94", "equivalent", "tried == len(casters): the original raises Exception, the mutant IndexError at casters[tried]; both raise, nothing in the repo catches IndexError (grep)")
put("A99 G1364 A101 A102", "equivalent", "the 'AI tried' marker is only counted by its target[0]; consumable_target_matches never matches side 'AI tried', and consume_consumables drops every marker with tries <= 1 (-1, +1, -2 all go at the first enemy end of turn); its dict/tries are read nowhere")
put("G3", "equivalent", "the client reads rawResult.metadata.newPVE (PVPManager.onTransactionComplete: getproperty metadata, getproperty newPVE, coerce Object, iffalse): a missing newPVE is as falsy as 0; the server reads it with .get()")
put("G691", "equivalent", "task = None vs '': only tested with `if task is None` / `if not task` afterwards, both falsy and the later code re-looks the task up")
put("G786", "equivalent", "get_last_fleet_name: the first condition clause tests fleet1_<zid> and the second clause (i=0) tests the same name; the start value of fleet_name is overwritten inside the loop or not used when the loop does not run")
put("G1257", "equivalent", "targeted None vs False: only used in if targeted / not targeted / targeted and enemy_turn, all falsy")
put("G1310", "equivalent", "the same `== 'enemy'` test twice joined by or; changing the second one changes nothing")
put("A124", "equivalent", "units that are not the live target have strength > 0 here; the target that died has strength 0 and a chip factor of 0 on itself (get_adjacent_factor(i, i) = 0), consumable_hit_rewards returns at damage <= 0, so >= 0 pays nothing more")
put("A81", "unreachable", "needs a caster of the enemy fleet with exactly 1 strength; casters have >= 85 (XML) and an enemy is never left at 1 (the 'inced' rules in every damage path)")
put("A125", "unreachable", "needs a unit with exactly 1 strength in a chip power's collateral loop; enemies are never left at 1 and no enemy secondary has a chipFactor (N76, N80-N82 are not any unit's secondary), the chip powers are player-cast")
put("A154", "unreachable", "needs a <unit> without a type attribute: all of the XML's units have one (grep: 0)")
put("A160 A161", "unreachable", "entries[-1] is the fallback for a player level above all <entry level>; every Titan's last entry has level 1000 (39 units checked), the game's levels are far below")
put("A290 A296", "unreachable", "the default of -unlockCost is used by a locked part without one: all 7 locked parts of the XML have unlockCost")
put("G733", "unreachable", "[1] was dropped from the three-None check: session['battle'] is only ever set as (list,list,list,ctx), (list,None,list,ctx) or (None,None,None,ctx); [0] and [2] None implies [1] None")
put("G1298", "unreachable", "lookup_items_by_type_and_subtype('consumable','consumable') already leaves the secondary-subtype powers out and no such item has a -secondary attribute (grep of the XML: 0)")
put("G1509", "unreachable", "differs only for a direct-impact damage in (0, 1]: the smallest positive di times its against mod in the XML is 5 (N12), so a shield always takes the same")
put("G1012", "gap", "closed: a map without a mastery entry started at 1 instead of 0 (island 0 got a free win bit, stored mastery wrong)", T + "test_the_first_win_of_a_new_map_starts_its_mastery_at_zero")
put("G1486", "gap", "closed: the power answer lost its metadata object (the client reads metadata.newPVE of every answer)", T + "test_every_answer_to_a_power_carries_its_metadata")
put("G354", "gap", "closed: a power kill of the last invader unit did not end the repel (the invader stayed in pvp.invaders)", T + "test_a_power_that_kills_the_last_invader_unit_ends_the_repel")
put("G689", "gap", "closed: the open-quest filter of the ally-power quest fight took the completed quests (StaleBattleReference, wrong units)", T + "test_a_quest_fight_with_an_ally_power_has_the_units_of_the_quests_task")

src = json.load(open("docs/denetim/hesap/test-kalitesi/tur2/savas/mut_results.json"))
todo = [k for k, v in src.items() if v["status"] in ("survived", "rewritten")]
assert sorted(todo) == sorted(CLS), (set(todo) ^ set(CLS))
out = {}
for k in todo:
    r = dict(src[k] and {"file": src[k]["file"], "line_tur2": src[k]["line"], "original": src[k]["original"], "mutant": src[k]["mutant"]})
    n = narrow.get(k, {})
    r["line_now"] = n.get("now_line")
    r["narrow"] = fix.get(k, n).get("narrow")
    r["full"] = fix.get(k, full.get(k, {})).get("full")
    r.update(CLS[k])
    out[k] = r
json.dump(out, open(f"{D}/siniflandirma.json", "w"), indent=1, ensure_ascii=False)
print(collections.Counter(v["class"] for v in out.values()), len(out))

with open(f"{D}/f2p.jsonl", "w") as f:
    for k, cond in (("G1012", None), ("G1486", None), ("G354", None), ("G689", None)):
        res = json.load(open(f"{D}/f2p_{k}.json"))[k]
        assert res["narrow"] == "killed", res
        f.write(json.dumps({"test": CLS[k]["killing_test"], "mutant": k, "file_line": f"{out[k]['file']}:{out[k]['line_now']}",
                            "mutation": f"{out[k]['original']} => {out[k]['mutant']}", "before": "failed", "after": "passed"}) + "\n")
