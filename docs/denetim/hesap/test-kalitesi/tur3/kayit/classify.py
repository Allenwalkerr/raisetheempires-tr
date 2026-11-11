"""Builds siniflandirma.json and the per-file numbers from the remut_*.json results (tur3) and the hand classification
of the survivors below (the reasons were checked by reading the code; the gaps were closed with new tests, see f2p.jsonl)."""
import collections
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
GAP = "gap (closed by a new test)"
SURV = {
    "save_engine": {
        "0": (GAP, "crash_log default True; test_the_crash_log_is_on_until_the_server_is_set_up (fresh import in a subprocess)"),
        "1": (GAP, "same test"),
        "22": (GAP, "lookup_objects_by_item_name: test_objects_are_looked_up_by_their_item_name; quest_engine counts built objects with it"),
        "102": ("equivalent", "store_backup pickles the dict at once (zlib.compress(pickle.dumps(backup))) inside create_backup, before anything can change the shared inner objects; the copy only protects the top-level dict, which copy.copy also does"),
        "125": ("log-only", "print of the database path"),
        "126": ("log-only", "print of the database path"),
        "161": (GAP, "defer_save_writes: g.pending_saves stayed after the block, a later store_session was held back and lost; test_another_save_is_written_at_once_after_a_deferred_block"),
        "168": ("log-only", "converted is only printed and guards a commit with nothing to commit"),
        "175": ("log-only", "converted is only printed (count) and used as a truthy guard"),
        "176": ("log-only", "converted is only printed; -1 per save is still truthy, so the commit still runs"),
        "177": ("log-only", "converted is only printed"),
        "179": ("log-only", "print text"),
        "180": ("log-only", "print text"),
        "153": ("gone", "the line was rewritten; the same operators on the current text (153b: 'and' -> 'or' after 'is not None', 153c: after 'user_object in save') are both killed (remut_supp_get_saves.json)"),
        "202": ("noop", "the round-2 JSON has original == mutant; the mutmut 2.5.1 operator on the old source gives XXsocialLevelGoodXX, killed now (remut_supp_validate.json)"),
    },
    "save_migration": {
        "0": ("log-only", "print text of the no-backup warning"),
        "12": ("log-only", "print text"),
    },
    "server_save": {
        "32": ("log-only", "print"),
        "45": ("equivalent", "SESSION_COOKIE_HTTPONLY False vs None: both give the same Set-Cookie header (no HttpOnly), checked by a request with each value"),
        "86": ("equivalent", "default host '' vs 'XXXX': is_known_host is False for both (not an IP, not localhost), same 403 answer"),
        "97": ("log-only", "print"),
        "107": ("log-only", "print"),
        "126": ("log-only", "print"),
        "191": ("log-only", "print"),
        "288": ("log-only", "print"),
        "302": ("log-only", "print"),
        "326": ("log-only", "pyamf encode logger flag (logging only)"),
        "340": ("log-only", "print"),
        "361": ("equivalent", "crash_log_editor None vs '': both falsy where it is read (`crash_log_editor and ...is_alive()`), and it is replaced by a Thread before it is used"),
    },
}
out = {}
summary = {}
for name in SURV:
    res = json.load(open(os.path.join(HERE, "remut_%s.json" % name)))
    rows = {}
    for k, v in res.items():
        if v["status"] == "killed":
            cls, why = "killed-now", "the full suite kills it"
        else:
            cls, why = SURV[name][k]
            assert v["status"] in ("survived", "gone", "noop"), (name, k, v["status"])
        rows[k] = {"line_now": v.get("line_now"), "original": v["original"], "mutant": v["mutant"],
                   "audit": v["audit"], "round2": v["round2"], "measured_now": v["status"], "class": cls, "why": why}
    out[name] = rows
    c = collections.Counter(r["class"] for r in rows.values())
    summary[name] = {"audit_surviving": len(rows),
                     "killed_after_round2": sum(1 for r in rows.values() if r["round2"] == "killed"),
                     "killed_now_before_new_tests": sum(1 for r in rows.values() if r["measured_now"] == "killed"),
                     "classes": dict(c)}
json.dump({"mutants": out, "summary": summary}, open(os.path.join(HERE, "siniflandirma.json"), "w"), indent=1,
          ensure_ascii=False)
print(json.dumps(summary, indent=1))
