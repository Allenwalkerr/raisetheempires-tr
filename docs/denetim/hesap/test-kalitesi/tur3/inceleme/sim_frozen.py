"""Simulate exe_check layouts with the source server (not frozen): cwd = app dir with its own ini."""
import os, shutil, sqlite3, subprocess, sys, time, urllib.request, urllib.error
from contextlib import closing

wt = sys.argv[1]
with_data = sys.argv[2] == "1"
root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "simrun_frozen")
shutil.rmtree(root, ignore_errors=True)
py = "<PY>"


def ini(app_dir, my_games):
    with open(os.path.join(app_dir, "RaiseTheEmpires.ini"), "w") as f:
        f.write("[Info]\nName=RaiseTheEmpires\n[InstallFolders]\nInstallPath=%s\nMyGamesPath=%s\n" % (app_dir, my_games))


def data(dst):
    if with_data:
        for f in ("gamesettings-converted.json", "questsettings-converted.json"):
            shutil.copy(os.path.join(wt, f), dst)
        shutil.copytree(os.path.join(wt, "allies"), os.path.join(dst, "allies"))


def run(app_dir, port):
    if with_data:
        os.makedirs(os.path.join(app_dir, "assets", "29oct2012"), exist_ok=True)
        shutil.copy(os.path.join(wt, "assets", "29oct2012", "en_US.xml"), os.path.join(app_dir, "assets", "29oct2012"))
    log = open(os.path.join(app_dir, "stdout.txt"), "w")
    p = subprocess.Popen([py, os.path.join(os.path.dirname(os.path.abspath(__file__)), "frozen_wrap.py"), "--no-popup", "--no-crash-log", "--port", str(port)],
                         cwd=app_dir, stdout=log, stderr=subprocess.STDOUT, env=dict(os.environ, PYTHONUNBUFFERED="1", RTE_SRC=wt))
    try:
        for _ in range(40):
            if p.poll() is not None:
                print("  process exited", p.returncode); break
            try:
                urllib.request.urlopen("http://127.0.0.1:%d/save-editor" % port, timeout=5)
            except urllib.error.HTTPError as e:
                print("  GET /save-editor ->", e.code); break
            except Exception:
                time.sleep(1); continue
            print("  GET /save-editor -> 200"); break
        time.sleep(1)
    finally:
        p.kill(); p.wait(); log.close()
    for l in open(os.path.join(app_dir, "stdout.txt"), encoding="utf-8", errors="replace").read().splitlines():
        if any(k in l for k in ("Root folder", "Instance folder", "SQLITE", "backups.db", "save.db", "Traceback", "Error")):
            print("  |", l[:200])


def files(base):
    for d, _, fs in os.walk(base):
        for f in fs:
            if f.endswith(".db"):
                print("  ", os.path.relpath(os.path.join(d, f), root))


a_app, a_games = os.path.join(root, "A", "app"), os.path.join(root, "A", "My Games")
os.makedirs(a_app); os.makedirs(a_games); ini(a_app, a_games); data(a_games)
print("A installed:"); run(a_app, 5191); files(os.path.join(root, "A"))

b_app = os.path.join(root, "B", "app")
os.makedirs(b_app); ini(b_app, "."); data(b_app)
sqlite3.connect(os.path.join(b_app, "save.db")).close()
with closing(sqlite3.connect(os.path.join(b_app, "backups.db"))) as con, con:
    con.execute("CREATE TABLE backups (id INTEGER PRIMARY KEY AUTOINCREMENT, save_id TEXT NOT NULL, saved_on REAL, "
                "replaced_on REAL, save_version TEXT, message TEXT, data BLOB NOT NULL)")
print("B portable (MyGamesPath=.):"); run(b_app, 5192); files(os.path.join(root, "B"))
p = os.path.join(b_app, "instance", "backups.db")
if os.path.exists(p):
    with closing(sqlite3.connect(p)) as con:
        print("  columns of instance/backups.db:", [r[1] for r in con.execute("PRAGMA table_info(backups)")])
