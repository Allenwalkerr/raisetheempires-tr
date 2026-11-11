"""Linux runner: re-applies the surviving mutants of tur2/savas/mut_results.json to the CURRENT source.
Usage (from the worktree root):  python mut_savas.py OUT.json [--stage narrow|full] [--ids A34,G3] [--in prev.json]
narrow: battle_turn_test + titan_lab_test + battle_test; full: all of test/. Each run has a timeout; file always restored."""
import json
import os
import subprocess
import sys
import time

WT = os.getcwd()
PY = os.environ.get("PY", "/tmp/claude-0/v312/bin/python")
LAUNCH = os.environ.get("LAUNCH", "/tmp/claude-0/launch/run_savas.py")
SRC = os.path.join(WT, "docs/denetim/hesap/test-kalitesi/tur2/savas/mut_results.json")
NARROW = ["test/battle_turn_test.py", "test/titan_lab_test.py", "test/battle_test.py"]
if os.environ.get("TESTS"):  # e.g. TESTS="test/battle_turn_test.py -k first_win": run only these (f2p check of a new test)
    NARROW = os.environ["TESTS"].split()


def locate(lines, orig, line):
    cands = [i for i, l in enumerate(lines) if orig in l]
    return min(cands, key=lambda i: abs(i - (line - 1))) if cands else None


def run(tests, timeout):
    env = dict(os.environ, PYTHONPATH=WT)
    p = subprocess.Popen([PY, LAUNCH, "-x", "-q", "-p", "no:cacheprovider"] + tests, cwd=WT, env=env,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
    try:
        out, _ = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, 9)
        p.communicate()
        return "timeout", ""
    text = out.decode("utf-8", "replace")
    first = next((l for l in text.splitlines() if l.startswith("FAILED") or l.startswith("ERROR")), "")
    return ("survived" if p.returncode == 0 else "killed" if p.returncode == 1 else "error"), first


def main():
    a = sys.argv[1:]
    out = a[0]
    stage = a[a.index("--stage") + 1] if "--stage" in a else "narrow"
    ids = a[a.index("--ids") + 1].split(",") if "--ids" in a else None
    res = json.load(open(a[a.index("--in") + 1])) if "--in" in a else {}
    ents = json.load(open(SRC))
    # --at A36=143,A37=143: tell the locator which current line the mutant belongs to (when several lines match)
    at = dict(x.split("=") for x in a[a.index("--at") + 1].split(",")) if "--at" in a else {}
    for k, e in ents.items():
        if e["status"] not in ("survived", "rewritten") or (ids and k not in ids):
            continue
        if stage == "full" and res.get(k, {}).get("narrow") != "survived":
            continue
        path = os.path.join(WT, e["file"])
        raw = open(path, "rb").read()
        lines = raw.decode("utf-8").split("\n")
        i = locate(lines, e["original"], int(at.get(k, e["line"])))
        r = res.setdefault(k, {"file": e["file"], "line": e["line"], "original": e["original"], "mutant": e["mutant"]})
        if i is None:
            r["narrow"] = "gone"
            json.dump(res, open(out, "w"), indent=1)
            print(k, "gone", flush=True)
            continue
        r["now_line"] = i + 1
        lines[i] = lines[i].replace(e["original"], e["mutant"], 1)
        try:
            open(path, "wb").write("\n".join(lines).encode("utf-8"))
            st, first = run(NARROW if stage == "narrow" else ["test/"], 300 if stage == "narrow" else 600)
        finally:
            open(path, "wb").write(raw)
        r[stage], r[stage + "_detail"] = st, first
        print(k, r["now_line"], stage, st, first, flush=True)
        json.dump(res, open(out, "w"), indent=1)


main()
