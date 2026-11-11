"""Turn 3: re-apply the round-2 mutants (tur2/kayit/remut_*.json) to the CURRENT source and run the FULL suite on each.

A mutant is rebuilt from the 'original' / 'mutant' fields of the round-2 JSON (both are one stripped source line):
the line is searched by text (the occurrence nearest to the recorded line number); "gone" if the text no longer exists.
Special cases: mutant '' removes the line (decorator removed); '(lines changed)' is read as "decorator line removed".

Usage (from the worktree root, which is copied to a private folder first so several workers can run at once):
  python remut3.py --wt <WT copy> --json <round-2 json> --file <source file> --out <result json> \
         --launcher <pytest launcher with its own argv[0]> [--keys 1,2,3] [--timeout 300]
Only ever writes the source file in --wt; the original text is always written back.
"""
import argparse
import json
import os
import signal
import subprocess
import sys
import time

PY = sys.executable


def run(wt, launcher, timeout, tests):
    env = dict(os.environ, PYTHONPATH=wt)
    cmd = [PY, launcher, "-x", "-q", "-p", "no:cacheprovider", "-p", "no:warnings"] + tests
    t = time.time()
    p = subprocess.Popen(cmd, cwd=wt, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
    try:
        out, _ = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)
        p.communicate()
        return "timeout", None, "", time.time() - t
    text = out.decode("utf-8", "replace")
    failed = [ln for ln in text.splitlines() if ln.startswith(("FAILED", "ERROR"))]
    status = "survived" if p.returncode == 0 else "killed"
    return status, p.returncode, (failed[0] if failed else text[-200:]), time.time() - t


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wt", required=True)
    ap.add_argument("--json", required=True)
    ap.add_argument("--file", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--launcher", required=True)
    ap.add_argument("--keys", default="")
    ap.add_argument("--timeout", type=float, default=300)
    ap.add_argument("tests", nargs="*", default=["test/"])
    a = ap.parse_args()
    rem = json.load(open(a.json, encoding="utf-8"))
    src_path = os.path.join(a.wt, a.file)
    with open(src_path, encoding="utf-8", newline="") as f:
        original = f.read()
    lines = original.splitlines(keepends=True)
    keys = [k for k in rem if not a.keys or k in a.keys.split(",")]
    results = {}
    if os.path.exists(a.out):
        results = json.load(open(a.out, encoding="utf-8"))
    for key in keys:
        if key in results:
            continue
        r = rem[key]
        orig, mut = r["original"], r["mutant"]
        if mut == "(lines changed)":
            mut = ""
        cands = [i for i, ln in enumerate(lines) if ln.strip() == orig]
        res = {"line_then": r["line"], "original": orig, "mutant": r["mutant"], "audit": r["audit"], "round2": r["now"]}
        if not cands:
            res["status"] = "gone"
            results[key] = res
            continue
        i = min(cands, key=lambda c: abs(c + 1 - r["line"]))
        ln = lines[i]
        indent = ln[: len(ln) - len(ln.lstrip())]
        eol = ln[len(ln.rstrip("\r\n")):]
        new_line = (indent + mut + eol) if mut else eol
        if new_line == ln:
            res["status"] = "noop"
            res["line_now"] = i + 1
            results[key] = res
            continue
        mutated = "".join(lines[:i] + [new_line] + lines[i + 1:])
        res["line_now"] = i + 1
        try:
            with open(src_path, "w", encoding="utf-8", newline="") as f:
                f.write(mutated)
            st, rc, det, secs = run(a.wt, a.launcher, a.timeout, a.tests)
        finally:
            with open(src_path, "w", encoding="utf-8", newline="") as f:
                f.write(original)
        res.update(status=st, rc=rc, detail=det[:300], seconds=round(secs, 1))
        results[key] = res
        json.dump(results, open(a.out, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
        print(key, st, rc, round(secs, 1), flush=True)
    json.dump(results, open(a.out, "w", encoding="utf-8"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
