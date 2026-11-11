"""Linux runner: re-applies the surviving mutants of tur2/odul/final_full_suite.jsonl to the CURRENT battle_engine.py
(the old line is searched at the lines it moved to, CRLF kept), runs the tests with a timeout, restores the file.

usage (from the worktree root):
  PY=<python> LAUNCHER=<pytest launcher with its own argv[0]> python harness.py <final_full_suite.jsonl> <out.jsonl>
      [--timeout s] -- <test paths>
"""
import json
import os
import signal
import subprocess
import sys
import time

PY = os.environ.get("PY", sys.executable)
LAUNCHER = os.environ["LAUNCHER"]
# old line number -> lines of the current file to look at
HINT = {136: [131, 143], 1403: [1454], 1452: [1503], 1453: [1504], 32: [32]}


def run(tests, timeout):
    env = dict(os.environ, PYTHONPATH=".", PYTHONUTF8="1")
    cmd = [PY, LAUNCHER, "-q", "-p", "no:cacheprovider", "-p", "no:warnings"] + tests
    t = time.time()
    p = subprocess.Popen(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
    try:
        out, _ = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)
        out, _ = p.communicate()
        return "timeout", time.time() - t, out.decode("utf-8", "replace")
    return p.returncode, time.time() - t, out.decode("utf-8", "replace")


def main():
    args = sys.argv[1:]
    sep = args.index("--")
    src, out = args[0], args[1]
    timeout = float(args[args.index("--timeout") + 1]) if "--timeout" in args else 300
    tests = args[sep + 1:]
    path = "battle_engine.py"
    with open(path, "rb") as f:
        original = f.read()
    lines = original.split(b"\n")
    with open(src, encoding="utf-8") as f:
        rows = [json.loads(l) for l in f]
    rows = [r for r in rows if r["status"] != "killed"]
    try:
        for r in rows:
            for ln in HINT[r["line"]]:
                text = lines[ln - 1].decode("utf-8")
                if text.count(r["old"]) != 1:
                    continue
                mutated = lines[:]
                mutated[ln - 1] = text.replace(r["old"], r["new"]).encode("utf-8")
                with open(path, "wb") as f:
                    f.write(b"\n".join(mutated))
                try:
                    rc, t, o = run(tests, timeout)
                finally:
                    with open(path, "wb") as f:
                        f.write(original)
                st = "survived" if rc == 0 else "timeout" if rc == "timeout" else "killed" if rc == 1 else "error"
                fails = [l.split(" - ")[0] for l in o.splitlines() if l.startswith(("FAILED", "ERROR"))]
                rec = {"id": r["id"], "old_line": r["line"], "line": ln, "old": r["old"], "new": r["new"],
                       "status": st, "seconds": round(t, 1), "failures": fails[:5]}
                print(json.dumps(rec, ensure_ascii=False), flush=True)
                with open(out, "a", encoding="utf-8") as f:
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    finally:
        with open(path, "wb") as f:
            f.write(original)


main()
