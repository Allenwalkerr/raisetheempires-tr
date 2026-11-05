import os, sys, threading, tempfile
wt = sys.argv[1]
sys.path.insert(0, wt); os.chdir(wt); sys.argv = ['x']
import save_engine as se, init_settings
d = tempfile.mkdtemp(dir=os.path.dirname(os.path.abspath(__file__)))
se.use_backup_database(f"sqlite:///{d}/backups.db")
eng = se._backup_db()
print("pool:", type(eng.pool).__name__, "connect args:", eng.dialect.create_connect_args(eng.url))
big = {"user_object": {"blob": os.urandom(300_000).hex()}}  # ~600KB of hex, compresses poorly-ish
errors = []
def worker(n):
    try:
        for i in range(15):
            se.store_backup("s%d" % (n % 2), dict(big, message="Level %d" % i), automatic=(i % 3 != 0))
    except Exception as e:
        errors.append(repr(e)[:150])
ts = [threading.Thread(target=worker, args=(n,)) for n in range(8)]
[t.start() for t in ts]; [t.join() for t in ts]
print("errors:", len(errors), errors[:2])
for s in ("s0", "s1"):
    b = se.list_backups({"session_id": "session:" + s})
    print(s, "total", len(b))
print("checked out connections after:", eng.pool.checkedout())
