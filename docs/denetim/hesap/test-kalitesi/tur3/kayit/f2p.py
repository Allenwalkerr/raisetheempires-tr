"""Fail-to-pass proof for the new tests: run each test with its mutant applied (must fail) and without (must pass).
Run from the worktree root: PYTHONPATH=. python f2p.py <launcher>   (writes f2p.jsonl next to this file)"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LAUNCHER = sys.argv[1]
CASES = [
    # (mutant id in remut_*.json, file, original line, mutant line, [tests])
    ("save_engine 0", "save_engine.py", "crash_log = True", "crash_log = False",
     ["test/save_backup_test.py::test_the_crash_log_is_on_until_the_server_is_set_up"]),
    ("save_engine 1", "save_engine.py", "crash_log = True", "crash_log = None",
     ["test/save_backup_test.py::test_the_crash_log_is_on_until_the_server_is_set_up"]),
    ("save_engine 22", "save_engine.py", "if e['itemName'] == id]", "if e['itemName'] != id]",
     ["test/save_backup_test.py::test_objects_are_looked_up_by_their_item_name"]),
    ("save_engine 161", "save_engine.py", 'g.pop("pending_saves", None)', 'g.pop("XXpending_savesXX", None)',
     ["test/save_server_test.py::test_another_save_is_written_at_once_after_a_deferred_block"]),
]


def run(tests):
    p = subprocess.run([sys.executable, LAUNCHER, "-q", "-p", "no:cacheprovider", "-p", "no:warnings"] + tests,
                       capture_output=True, text=True, timeout=300, env=dict(os.environ, PYTHONPATH="."))
    return "passed" if p.returncode == 0 else "failed"


with open(os.path.join(HERE, "f2p.jsonl"), "w") as out:
    for mid, fname, orig, mut, tests in CASES:
        text = open(fname, newline="").read()
        assert text.count(orig) == 1, (mid, text.count(orig))
        try:
            open(fname, "w", newline="").write(text.replace(orig, mut))
            before = run(tests)
        finally:
            open(fname, "w", newline="").write(text)
        after = run(tests)
        for t in tests:
            rec = {"test": t, "mutant": mid + ": " + orig + " => " + mut, "file_line": fname, "before": before,
                   "after": after}
            out.write(json.dumps(rec) + "\n")
            print(rec, flush=True)
