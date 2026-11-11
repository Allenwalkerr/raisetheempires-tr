"""Hand-made mutants for test/parts_building_test.py. Run from the repo root:
PYTHONPATH=. python docs/denetim/hesap/test-kalitesi/tur3/parca/mutants.py <launcher.py>
Writes f2p.jsonl next to this script."""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LAUNCHER = sys.argv[1]
MUTANTS = [
    ("state_machine.py", "                parts_building.remove_parts(cur_object, state)", "                pass",
     "hook removed"),
    ("parts_building.py", "    if state.get(\"-className\") not in DIALOG_CLASSES:\n        return\n", "", "no class check"),
    ("parts_building.py", "COUNT_VARIANTS = (2, 3, 4, 5, 6)", "COUNT_VARIANTS = ()", "always countv1"),
    ("parts_building.py", "if items.get(code) and items[code] >= count:", "if items.get(code):", "no >= check"),
    ("parts_building.py", "        if count < float(modifier[\"-min\"]):", "        if False:", "no min clamp"),
    ("parts_building.py", "        elif count > float(modifier[\"-max\"]):", "        elif False:", "no max clamp"),
    ("parts_building.py",
     "    experiment = item.get(\"partsExperiment\")\n    if experiment is None:\n        return _int(part.get(\"-count\"))\n",
     "    experiment = item.get(\"partsExperiment\")\n", "no plain count"),
    # not listed: dropping `step == "setState"` from the hook changes nothing observable (place starts at state 0, which
    # is no parts dialog; speedUp and tending do not click), so that part of the condition is only a guard.
]
out = []
for path, old, new, name in MUTANTS:
    src = open(path, newline="").read()
    assert src.count(old) == 1, (name, src.count(old))
    open(path, "w", newline="").write(src.replace(old, new))
    try:
        r = subprocess.run([sys.executable, LAUNCHER, "-q", "-p", "no:cacheprovider", "test/parts_building_test.py"],
                           capture_output=True, text=True, timeout=300)
        failed = [l.split("::")[1].split(" ")[0] for l in r.stdout.splitlines() if l.startswith("FAILED")]
    finally:
        open(path, "w", newline="").write(src)
    out.append({"mutant": name, "file": path, "failed_tests": failed, "before": "failed" if failed else "passed",
                "after": "passed"})
    print(name, failed, flush=True)
with open(os.path.join(HERE, "f2p.jsonl"), "w") as f:
    for o in out:
        f.write(json.dumps(o) + "\n")
