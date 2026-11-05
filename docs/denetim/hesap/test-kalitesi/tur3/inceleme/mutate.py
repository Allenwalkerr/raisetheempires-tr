import os, subprocess, sys
wt = sys.argv[1]
only = sys.argv[2:]  # optional mutant ids
py = "<PY>"
runner = "<LAUNCHER>"

M = [
    ("M1 backups.db back in MyGamesPath", "save_engine.py",
     'path = os.path.join(os.path.dirname(save_db_path), "backups.db")',
     'path = os.path.join(my_games_path(), "backups.db")'),
    ("M2 no migration move", "save_engine.py",
     'if os.path.exists(old_path) and not os.path.exists(path):',
     'if False:'),
    ("M3 migration overwrites existing", "save_engine.py",
     'if os.path.exists(old_path) and not os.path.exists(path):',
     'if os.path.exists(old_path) and not os.path.samefile(old_path, path) if os.path.exists(path) else os.path.exists(old_path):'),
    ("M4 no safety copy", "save_engine.py",
     '        shutil.copy(old_path, backup_save_dir_path)\n', ''),
    ("M5 no ALTER TABLE for old schema", "save_engine.py",
     'if "automatic" not in [c["name"] for c in inspect(_backup_engine).get_columns("backups")]:',
     'if False:'),
    ("M6 prune ignores automatic flag (prunes all kinds)", "save_engine.py",
     'select(Backup.id).where(Backup.save_id == save_id, Backup.automatic)',
     'select(Backup.id).where(Backup.save_id == save_id)'),
    ("M7 prune on every insert, deliberate too", "save_engine.py",
     'if automatic and settings.max_backups:', 'if settings.max_backups:'),
    ("M8 quest_engine level ups deliberate", "quest_engine.py",
     'create_backup("Level " + level["-num"], automatic=True)', 'create_backup("Level " + level["-num"])'),
    ("M9 state_machine level ups deliberate", "state_machine.py",
     'create_backup("Level " + level["-num"], automatic=True)', 'create_backup("Level " + level["-num"])'),
    ("M10 --max-backups ignored", "init_settings.py",
     '            max_backups = int(a)', '            pass'),
    ("M11 0 means keep none", "save_engine.py",
     'if automatic and settings.max_backups:', 'if automatic:'),
    ("M12 negative accepted", "init_settings.py",
     'if not a.isdigit():', 'if not a.lstrip("-").isdigit():'),
    ("M13 nested chain all deliberate", "save_engine.py",
     'store_backup(_save_id(save), backup, str(backup.get("message", "")).startswith("Level "))',
     'store_backup(_save_id(save), backup)'),
    ("M14 nested chain truncated to max_backups like before", "save_engine.py",
     'for backup in reversed(chain):', 'for backup in reversed(chain[:settings.max_backups]):'),
    ("M15 use_backup_database does not dispose", "save_engine.py",
     '            _backup_engine.dispose()\n', '            pass\n'),
    ("M16 base_path ignores frozen", "save_engine.py",
     "return Path(sys.executable).parent if getattr(sys, 'frozen', False) else Path(__file__).parent",
     "return Path(__file__).parent"),
    ("M17 server wires backups to MyGamesPath", "empires-server.py",
     'use_backup_database(f"sqlite:///{backup_database_path(save_db_path)}")',
     'backup_database_path(save_db_path); use_backup_database(f"sqlite:///{os.path.join(my_games_path(), \'backups.db\')}")'),
    ("M18 old rows automatic=1 on ALTER", "save_engine.py",
     'automatic = Column(Boolean, nullable=False, default=False, server_default=false())',
     'automatic = Column(Boolean, nullable=False, default=False, server_default=text("1"))'),
    ("M19 off-by-one keep max_backups-1", "save_engine.py",
     '.offset(settings.max_backups)', '.offset(settings.max_backups - 1)'),
]

for name, f, old, new in M:
    mid = name.split()[0]
    if only and mid not in only:
        continue
    p = os.path.join(wt, f)
    orig = open(p, encoding="utf-8", newline="").read()
    if orig.count(old) != 1:
        print(name, ": PATTERN NOT FOUND", orig.count(old)); continue
    open(p, "w", encoding="utf-8", newline="").write(orig.replace(old, new))
    try:
        r = subprocess.run([py, runner, "-q", "-p", "no:cacheprovider", "-x", "test/"], cwd=wt,
                           env=dict(os.environ, PYTHONPATH="."), capture_output=True, text=True, timeout=600)
        last = [l for l in r.stdout.splitlines() if l.strip()][-1:] or ["?"]
        failed = [l for l in r.stdout.splitlines() if l.startswith("FAILED") or l.startswith("ERROR")]
        print(("KILLED  " if r.returncode else "SURVIVED"), name, "|", last[0], "|", "; ".join(failed)[:200])
    finally:
        open(p, "w", encoding="utf-8", newline="").write(orig)
