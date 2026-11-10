"""Where do save.db and backups.db end up when the built empires-server.exe runs?

Usage (Windows, in a command prompt):
    py exe_check_fixed.py <path\\to\\empires-server.exe> <path\\to\\raisetheempires checkout or source zip folder>

Layout A "installed": exe + ini in A\\app, MyGamesPath = A\\My Games (absolute path, like the installer writes).
Layout B "portable":  exe + ini in B\\app with MyGamesPath=. and a save.db plus an OLD backups.db (old schema, one
                      backup row) next to the exe, as a pre-#46-fix version left them.
The game data files the server needs at startup are copied from the checkout (the exe does not bundle them).
Prints PASS/FAIL lines; everything is created in a fresh "exe_check_run" folder next to this script.
"""
import os, pickle, shlex, shutil, sqlite3, subprocess, sys, time, urllib.error, urllib.request, zlib
from contextlib import closing

exe, src = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
fake = os.environ.get("RTE_EXE_CMD")  # testing only: command line that stands in for the exe
root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "exe_check_run")
shutil.rmtree(root, ignore_errors=True)
results = []


def check(name, ok):
    results.append(ok)
    print("  %s  %s" % ("PASS" if ok else "FAIL", name))


def ini(app_dir, my_games):
    with open(os.path.join(app_dir, "RaiseTheEmpires.ini"), "w") as f:
        f.write("[Info]\nName=RaiseTheEmpires\n[InstallFolders]\nInstallPath=%s\nMyGamesPath=%s\n" % (app_dir, my_games))


def game_files(app_dir, my_games):
    shutil.copy(exe, app_dir) if not fake else None
    for f in ("gamesettings-converted.json", "questsettings-converted.json"):
        shutil.copy(os.path.join(src, f), my_games)
    shutil.copytree(os.path.join(src, "allies"), os.path.join(my_games, "allies"))
    os.makedirs(os.path.join(app_dir, "assets", "29oct2012"))
    shutil.copy(os.path.join(src, "assets", "29oct2012", "en_US.xml"), os.path.join(app_dir, "assets", "29oct2012"))


def run(app_dir, port):
    cmd = (shlex.split(fake) if fake else [os.path.join(app_dir, "empires-server.exe")]) + \
        ["--no-popup", "--no-crash-log", "--port", str(port)]
    with open(os.path.join(app_dir, "stdout.txt"), "w") as log:
        p = subprocess.Popen(cmd, cwd=app_dir, stdout=log, stderr=subprocess.STDOUT,
                             env=dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8"))
        try:
            for _ in range(90):
                if p.poll() is not None:
                    print("  server stopped by itself, see", os.path.join(app_dir, "stdout.txt"))
                    break
                try:
                    urllib.request.urlopen("http://127.0.0.1:%d/save-editor" % port, timeout=5)  # opens backups.db
                    break
                except urllib.error.HTTPError:
                    break
                except Exception:
                    time.sleep(1)
            time.sleep(1)
        finally:
            p.kill()
            p.wait()
    for line in open(os.path.join(app_dir, "stdout.txt"), encoding="utf-8", errors="replace"):
        if any(k in line for k in ("Root folder", "Instance folder", "SQLITE", "backups.db", "save.db", "Error")):
            print("  |", line.rstrip()[:220])


def columns(path):
    with closing(sqlite3.connect(path)) as con:
        return [r[1] for r in con.execute("PRAGMA table_info(backups)")]


# A: installed
a_app, a_games = os.path.join(root, "A", "app"), os.path.join(root, "A", "My Games")
os.makedirs(a_app); os.makedirs(a_games)
ini(a_app, a_games); game_files(a_app, a_games)
print("A installed (MyGamesPath = %s):" % a_games)
run(a_app, 5091)
check("save.db in My Games", os.path.exists(os.path.join(a_games, "save.db")))
check("backups.db in My Games, next to save.db", os.path.exists(os.path.join(a_games, "backups.db")))
check("no backups.db in the program folder", not any("backups.db" in fs for _, _, fs in os.walk(a_app)))

# B: portable with an old backups.db next to the exe
b_app = os.path.join(root, "B", "app")
os.makedirs(b_app)
ini(b_app, "."); game_files(b_app, b_app)
sqlite3.connect(os.path.join(b_app, "save.db")).close()
with closing(sqlite3.connect(os.path.join(b_app, "backups.db"))) as con, con:
    con.execute("CREATE TABLE backups (id INTEGER PRIMARY KEY AUTOINCREMENT, save_id TEXT NOT NULL, saved_on REAL, "
                "replaced_on REAL, save_version TEXT, message TEXT, data BLOB NOT NULL)")
    con.execute("INSERT INTO backups (save_id, saved_on, replaced_on, save_version, message, data) VALUES "
                "('old-save', 1.0, 2.0, '0.08a', 'my old backup', ?)", (zlib.compress(pickle.dumps({"n": 1})),))
print("B portable (MyGamesPath=.):")
run(b_app, 5092)
new = os.path.join(b_app, "instance", "backups.db")
check("save.db moved to instance\\", os.path.exists(os.path.join(b_app, "instance", "save.db")))
check("backups.db moved to instance\\, next to save.db", os.path.exists(new))
check("old backups.db no longer next to the exe", not os.path.exists(os.path.join(b_app, "backups.db")))
check("safety copy in backup-save-db\\", os.path.exists(os.path.join(b_app, "backup-save-db", "backups.db")))
if os.path.exists(new):
    check("old schema upgraded (column 'automatic' added)", "automatic" in columns(new))
    with closing(sqlite3.connect(new)) as con:
        rows = con.execute("SELECT message, automatic FROM backups WHERE save_id = 'old-save'").fetchall()
    check("old backup row kept and counted as made on purpose", rows == [("my old backup", 0)])

print("\nRESULT:", "ALL PASS" if results and all(results) else "SOMETHING FAILED (send the whole window text)")
