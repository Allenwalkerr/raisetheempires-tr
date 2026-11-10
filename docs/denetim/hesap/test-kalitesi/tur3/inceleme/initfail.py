"""First _backup_db() call fails half way (e.g. 'database is locked' during the ALTER); is the migration retried?"""
import os, sys, sqlite3, tempfile
from contextlib import closing
wt = sys.argv[1]
sys.path.insert(0, wt); os.chdir(wt); sys.argv = ['x']
import save_engine as se
import sqlalchemy

d = tempfile.mkdtemp(dir=os.path.dirname(os.path.abspath(__file__)))
legacy = os.path.join(d, "backups.db")
with closing(sqlite3.connect(legacy)) as con, con:
    con.execute("CREATE TABLE backups (id INTEGER PRIMARY KEY AUTOINCREMENT, save_id TEXT NOT NULL, saved_on REAL, "
                "replaced_on REAL, save_version TEXT, message TEXT, data BLOB NOT NULL)")
se.use_backup_database(f"sqlite:///{legacy}")

real_inspect = se.inspect
calls = {"n": 0}
def flaky_inspect(x):
    calls["n"] += 1
    if calls["n"] == 1:
        raise sqlalchemy.exc.OperationalError("PRAGMA table_info", {}, Exception("database is locked"))
    return real_inspect(x)
se.inspect = flaky_inspect

try:
    se.store_backup("abc", {"message": "first"})
except Exception as e:
    print("1st store_backup:", type(e).__name__, str(e)[:80])
for i in range(2):
    try:
        se.store_backup("abc", {"message": "Level %d" % i}, automatic=True)
        print("later store_backup: ok")
    except Exception as e:
        print("later store_backup:", type(e).__name__, str(e).splitlines()[0][:100])
print("inspect called", calls["n"], "time(s)")
