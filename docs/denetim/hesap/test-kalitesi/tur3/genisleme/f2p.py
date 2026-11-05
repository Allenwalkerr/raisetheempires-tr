"""Fail-to-pass for the expansion price fix (pay_expansion in empires-server.py): each mutant is written into the
file, the expansion tests are run, the original is written back. Usage, from the repo root:
  python docs/denetim/hesap/test-kalitesi/tur3/genisleme/f2p.py <python> <launcher> > f2p.jsonl"""
import json
import os
import subprocess
import sys

PATH = "empires-server.py"
TESTS = ["test/server_handlers_test.py", "-k", "expansion"]
MUTANTS = [
    ("no payment (the bug)", "        pay_expansion(param['code'])  # before the bit is set, like the client",
     "        pass"),
    ("Math.pow instead of the client's loop", "        return int(int(cost) * factor)",
     "        return int(int(cost) * scalar ** max(n, 0))"),
    ("rounded instead of truncated", "        return int(int(cost) * factor)",
     "        return int(round(int(cost) * factor))"),
    ("keys taken even when too few", "        if inventory.get(key[1:], 0) >= need:",
     "        if True:"),
    ("n counted after the new bit", "    n = sum(bin(word & 0xFFFFFFFF).count(\"1\") for word in player[\"expansions\"][\"data\"]) - \\",
     "    n = 1 + sum(bin(word & 0xFFFFFFFF).count(\"1\") for word in player[\"expansions\"][\"data\"]) - \\"),
    ("cash attribute charged too", "for k, v in (item.get(\"cost\") or {}).items() if k != \"-cash\"})",
     "for k, v in (item.get(\"cost\") or {}).items()})"),
    ("item scalar used for coins", "    resource_scalar = float(gamesettings.get('-expansionResourceScalar', 1.5))",
     "    resource_scalar = float(gamesettings.get('-expansionItemScalar', 1.5))"),
]


def run(py, launcher):
    env = dict(os.environ, PYTHONPATH=os.getcwd())
    p = subprocess.run([py, launcher, "-q", "-p", "no:cacheprovider", "-p", "no:warnings"] + TESTS,
                       capture_output=True, text=True, env=env, timeout=300)
    return [l.split(" - ")[0] for l in p.stdout.splitlines() if l.startswith("FAILED")], p.returncode


def main(py, launcher):
    original = open(PATH, "rb").read()
    ending = b"\r\n" if b"\r\n" in original else b"\n"
    try:
        for name, old, new in MUTANTS:
            text = original.decode("utf-8")
            assert text.count(old) == 1, name
            open(PATH, "wb").write(text.replace(old, new).encode("utf-8"))
            failed, code = run(py, launcher)
            open(PATH, "wb").write(original)
            print(json.dumps({"mutant": name, "file_line": PATH + ":pay_expansion", "before": "failed" if code else
                              "passed", "failing_tests": failed}))
        failed, code = run(py, launcher)
        print(json.dumps({"mutant": None, "after": "passed" if code == 0 else "failed", "failing_tests": failed}))
    finally:
        open(PATH, "wb").write(original)
    assert ending in open(PATH, "rb").read()


if __name__ == "__main__":
    main(*sys.argv[1:])
