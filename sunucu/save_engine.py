import copy
import configparser
import sqlite3
import zlib
from contextlib import closing, contextmanager
import json
import os
import shutil
import sys
import threading
from datetime import datetime
from functools import reduce
from pathlib import Path

import daiquiri
import editor
from flask import session, current_app, g, has_request_context
import logging

from flask_session.sqlalchemy import SqlAlchemySessionInterface
from flask_sqlalchemy import SQLAlchemy
from itsdangerous import want_bytes
try:
    import cPickle as pickle
except ImportError:
    import pickle


crash_log = True

db = SQLAlchemy()

def lookup_object(id):
    [game_object] = [e for e in session['user_object']["userInfo"]["world"]["objects"] if e['id'] == id]
    return game_object


def lookup_object_save(save, id):
    [game_object] = [e for e in save['user_object']["userInfo"]["world"]["objects"] if e['id'] == id]
    return game_object


def lookup_objects_by_item_name(id):
    return [e for e in session['user_object']["userInfo"]["world"]["objects"] if e['itemName'] == id]


def lookup_objects_save_by_position(save, x, y, r):
    return [e for e in save['user_object']["userInfo"]["world"]["objects"]
            if x <= int(e["position"].split(",")[0]) <= (x + r) and
            y <= int(e["position"].split(",")[1]) <= (y + r)]


# Backups used to be stored inside the save as a chain (session["backup"]["backup"]...), so every level up added a
# full copy of the save to it and the whole chain was rewritten on every request. They now live in a separate
# database and only the newest MAX_BACKUPS per save are kept.
MAX_BACKUPS = 20
BACKUP_KEYS = ['user_object', 'quests', 'battle', 'fleets', 'population', 'saved', 'saved_on', 'save_version',
               'original_save_version']


def backup_db_path():
    return os.path.join(my_games_path(), "backups.db")


def _backup_db():
    con = sqlite3.connect(backup_db_path())
    con.execute("CREATE TABLE IF NOT EXISTS backups (id INTEGER PRIMARY KEY AUTOINCREMENT, save_id TEXT NOT NULL, "
                "saved_on REAL, replaced_on REAL, save_version TEXT, message TEXT, data BLOB NOT NULL)")
    con.execute("CREATE INDEX IF NOT EXISTS backups_save_id ON backups (save_id, id)")
    return con


def _save_id(save):
    """The server side session id, also for saves read from the database (where it is "session:<sid>")."""
    sid = str(getattr(save, "sid", None) or save.get("session_id") or "local")
    return sid[len("session:"):] if sid.startswith("session:") else sid


def store_backup(save_id, backup):
    with closing(_backup_db()) as con, con:
        con.execute("INSERT INTO backups (save_id, saved_on, replaced_on, save_version, message, data) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (save_id, backup.get('saved_on'), backup.get('replaced_on'), str(backup.get('save_version')),
                     str(backup.get('message', '')), zlib.compress(pickle.dumps(backup, pickle.HIGHEST_PROTOCOL))))
        con.execute("DELETE FROM backups WHERE save_id = ? AND id NOT IN "
                    "(SELECT id FROM backups WHERE save_id = ? ORDER BY id DESC LIMIT ?)",
                    (save_id, save_id, MAX_BACKUPS))


def list_backups(save):
    """Newest first: [(id, {'saved_on', 'replaced_on', 'save_version', 'message'})]."""
    if not os.path.exists(backup_db_path()):
        return []
    with closing(_backup_db()) as con:
        rows = con.execute("SELECT id, saved_on, replaced_on, save_version, message FROM backups "
                           "WHERE save_id = ? ORDER BY id DESC", (_save_id(save),)).fetchall()
    return [(r[0], {'saved_on': r[1], 'replaced_on': r[2], 'save_version': r[3], 'message': r[4]}) for r in rows]


def load_backup(save, backup_id):
    with closing(_backup_db()) as con:
        row = con.execute("SELECT data FROM backups WHERE save_id = ? AND id = ?",
                          (_save_id(save), backup_id)).fetchone()
    return pickle.loads(zlib.decompress(row[0])) if row else None


DELETE_BACKUP_MESSAGE = "Before deleting the save game"


def list_deleted_backups():
    """Newest first: [(id, info)] of the backups made when a save game was deleted, for saves that are gone from
    save.db (a backup is bound to the id of its save, which a new session does not have)."""
    if not os.path.exists(backup_db_path()):
        return []
    live = {_save_id({"session_id": record.session_id}) for record in get_all_sessions()}
    with closing(_backup_db()) as con:
        rows = con.execute("SELECT id, save_id, saved_on, replaced_on, save_version, message FROM backups "
                           "WHERE message = ? ORDER BY id DESC", (DELETE_BACKUP_MESSAGE,)).fetchall()
    return [(r[0], {'saved_on': r[2], 'replaced_on': r[3], 'save_version': r[4], 'message': r[5]})
            for r in rows if r[1] not in live]


def load_deleted_backup(backup_id):
    """The backup with this id if it is one of list_deleted_backups, else None."""
    if backup_id not in [found for found, _ in list_deleted_backups()]:
        return None
    with closing(_backup_db()) as con:
        row = con.execute("SELECT data FROM backups WHERE id = ?", (backup_id,)).fetchone()
    return pickle.loads(zlib.decompress(row[0])) if row else None


def drop_backup(backup_id):
    with closing(_backup_db()) as con, con:
        con.execute("DELETE FROM backups WHERE id = ?", (backup_id,))


def move_nested_backups(save):
    """Moves an old in-save backup chain to the backup database. Returns True if the save was changed."""
    chain = []
    node = save
    while isinstance(node.get("backup"), dict):
        node = node["backup"]
        chain.append({k: v for k, v in node.items() if k != "backup"})
    if "backup" not in save:
        return False
    for backup in reversed(chain[:MAX_BACKUPS]):  # oldest first, so ids keep the original order
        store_backup(_save_id(save), backup)
    del save["backup"]
    return True


def backup_snapshot():
    """A copy of the parts of the save game that a backup holds, as they are now."""
    return copy.deepcopy({k: v for k, v in session.items() if k in BACKUP_KEYS})


def create_backup(message, snapshot=None):
    """Backs the save game up; `snapshot` (see backup_snapshot) backs up the save as it was when that was taken."""
    timestamp = datetime.now().timestamp()
    backup = copy.deepcopy(snapshot) if snapshot is not None else backup_snapshot()
    backup['replaced_on'] = timestamp
    backup['message'] = message
    store_backup(_save_id(session), backup)
    session['saved_on'] = timestamp

def save_database_uri(root_path, instance_path):
    save_db_path = os.path.join(my_games_path(), "save.db")

    if os.path.samefile(my_games_path(), root_path):
        new_save_db_path = os.path.join(instance_path, "save.db")
        if os.path.exists(save_db_path):
            if not os.path.exists(new_save_db_path):
                print("INFORMATION: You're running from source, and because of Flask update save.db has to be moved to the instance folder. Installs out of folder should be unaffected")
                if not os.path.exists(instance_path):
                    os.makedirs(instance_path)
                backup_save_dir_path = os.path.join(my_games_path(), "backup-save-db")
                if not os.path.exists(backup_save_dir_path):
                    os.makedirs(backup_save_dir_path)
                shutil.copy(save_db_path, backup_save_dir_path)
                shutil.move(save_db_path, new_save_db_path)
                print("Moved your save.db to", instance_path, "and a backup can be found at", backup_save_dir_path)
            else:
                print("WARNING: You have a save.db in both the root as the instance folder (when running from source), only the instance one will be used!")
        save_db_path = new_save_db_path

    print("SQLITE", f"sqlite:///{save_db_path}")

    return f"sqlite:///{save_db_path}"


def my_games_path():
    return config['InstallFolders']['MyGamesPath']


def install_path():
    return config['InstallFolders']['InstallPath']


def base_path():
    return Path(sys.executable).parent if getattr(sys, 'frozen', False) else Path(__file__).resolve().parent.parent


def log_path():
    if os.path.exists(my_games_path()):
        return my_games_path()
    else:
        print("Warning: folder in My games missing, falling back to install folder.")
        return "."


def set_crash_log(toggle):
    global crash_log

    crash_log = toggle


def exception_handler(exc_type, exc_value, exc_traceback):
    if issubclass(exc_type, KeyboardInterrupt):
        sys.__excepthook__(exc_type, exc_value, exc_traceback)
        return

    logger.error("Uncaught exception", exc_info=(exc_type, exc_value, exc_traceback))
    if crash_log:
        text = editor.edit(filename=os.path.join(log_path(), "log.txt"))

# logger = logging.getLogger(__name__)
# handler = logging.StreamHandler(stream=sys.stdout)
# logger.addHandler(handler)


config = configparser.ConfigParser()
config.read('RaiseTheEmpires.ini')

daiquiri.setup(level=logging.INFO, outputs=(
    daiquiri.output.Stream(sys.stdout),
    daiquiri.output.File(os.path.join(log_path(), "log.txt"), formatter=daiquiri.formatter.TEXT_FORMATTER),
    ))
logger = daiquiri.getLogger(__name__)

sys.excepthook = exception_handler


def get_all_sessions():
    sess_int: SqlAlchemySessionInterface = current_app.session_interface
    sess_model = sess_int.sql_session_model
    # record = sess_model.query.filter_by(
    #         id=17).first()
    records = sess_model.query.all()
    return records

def decode_save(serialized_save):
    try:
        sess_int: SqlAlchemySessionInterface = current_app.session_interface
        return sess_int.serializer.decode(serialized_save)
    except Exception as e:
        print("Skipping corrupt save")
        print(e)
        return None


def get_saves():
    """Every save game in save.db. A save that is not one by validate_save (a corrupt one) is left out: the calls that
    look through the saves for another player read its userInfo.player, as the pages that list the saves check it."""
    return [enrich_save(save, record) for record in get_all_sessions() for save in [decode_save(want_bytes(record.data))] if save is not None and 'user_object' in save and validate_save(save)]


def enrich_save(save, record):
    save["session_id"] = record.session_id
    if has_request_context():  # how the save was when read: write_session adds only what the request changed to it
        g.setdefault("save_baselines", {})[id(save)] = (save, bytes(want_bytes(record.data)))
    return save


def store_session(save):
    """Writes another save game. During a call of the game (see defer_save_writes) only when the call succeeds."""
    pending = g.get("pending_saves") if has_request_context() else None
    if pending is not None:
        pending.append(save)
    else:
        write_session(save)


def after_call(action):
    """Runs `action()` (a write to a file outside the save game) when the call of the game that is running succeeds,
    and not at all if it fails; outside a call it runs at once."""
    pending = g.get("pending_actions") if has_request_context() else None
    if pending is not None:
        pending.append(action)
    else:
        action()


@contextmanager
def defer_save_writes():
    """Other save games and files written in this block are written when it ends without an error, and not at all if
    it fails: a failed call's own changes are undone, so must be its changes to the other saves (store_session) and to
    the files (after_call)."""
    g.pending_saves = []
    g.pending_actions = []
    try:
        yield
        for save in g.pending_saves:
            write_session(save)
        for action in g.pending_actions:
            action()
    finally:
        g.pop("pending_saves", None)
        g.pop("pending_actions", None)


# How long a write to another save waits for that save's lock. Two requests of two saves that write to each other
# each hold their own lock and wait for the other's, so they can only get out by giving up the wait (see write_session)
OTHER_SAVE_LOCK_TIMEOUT = 3


def merge_changes(base, mine, current):
    """`current` with the changes that `mine` has made to `base` (what it was when read): a key that `mine` added or
    changed is set, a key it removed is removed, one it left as it was keeps its value in `current`. Dicts are
    merged key by key, anything else (lists, numbers, text) is taken whole."""
    for key in set(base) | set(mine):
        if key in base and key in mine and base[key] == mine[key]:
            continue
        if key not in mine:
            current.pop(key, None)
        elif isinstance(mine[key], dict) and isinstance(base.get(key), dict) and isinstance(current.get(key), dict):
            merge_changes(base[key], mine[key], current[key])
        else:
            current[key] = mine[key]
    return current


def write_session(save):
    """Writes another save game. That save may be open in another request (its player's other browser) that has read
    it already and writes it back when it ends, so this waits for that request (its lock, see
    AssetSkippingSessionInterface) and then adds only the changes made to the save, to the save as it is now."""
    sess_int: SqlAlchemySessionInterface = current_app.session_interface
    sess_model = sess_int.sql_session_model
    lock = None
    if hasattr(sess_int, "save_lock"):
        lock = sess_int.save_lock(save["session_id"])
        if has_request_context() and lock is g.get("save_lock"):
            lock = None  # the save of this very request: it has the lock
    locked = lock is not None and lock.acquire(timeout=OTHER_SAVE_LOCK_TIMEOUT)
    if lock is not None and not locked:
        print("WARNING: writing", save["session_id"], "without its lock (waited", OTHER_SAVE_LOCK_TIMEOUT, "s)")
    try:
        record = sess_model.query.filter_by(session_id=save["session_id"]).populate_existing().first()
        mine = dict(save)
        read = g.get("save_baselines", {}).get(id(save)) if has_request_context() else None
        if read is not None and read[0] is save and bytes(want_bytes(record.data)) != read[1]:
            # changed since it was read: not just overwritten
            mine = merge_changes(sess_int.serializer.decode(read[1]), mine, sess_int.serializer.decode(want_bytes(record.data)))
        record.data = sess_int.serializer.encode(mine)  # like the server's own saves: msgpack, not pickle
        sess_int.client.session.commit()
    finally:
        if locked:
            lock.release()


def convert_pickled_saves():
    """Saves written by older versions (other saves visited or invaded, savespacks) are pickles. flask-session still
    reads them but plans to stop that in 1.0, so write them again in the server's own format."""
    sess_int: SqlAlchemySessionInterface = current_app.session_interface
    converted = 0
    for record in get_all_sessions():
        data = want_bytes(record.data)
        if not data.startswith(b"\x80"):  # every pickle protocol from 2 on starts like this, msgpack maps never do
            continue
        try:
            record.data = sess_int.serializer.encode(pickle.loads(data))
            converted += 1
        except Exception as error:
            print("Could not convert save", record.session_id, error)
    if converted:
        sess_int.client.session.commit()
        print("Converted", converted, "saves from pickle to msgpack")


def validate_save(save, blank_allowed = False):
    player = get_dict(save, "user_object", "userInfo", "player")
    return (isinstance(player.get("level"), int) and
            isinstance(player.get("uid", {}), int) and
            isinstance(get_dict(save, "user_object", "userInfo").get("worldName"), str) and
            isinstance(player.get("xp", {}), (int, float)) and
            isinstance(player.get("playerResourceType", {}), int) and
            isinstance(get_dict(save, "user_object", "userInfo", "world", "resources").get("coins"), (int, float)) and
            isinstance(player.get("socialXpGood", {}), (int, float)) and
            isinstance(player.get("socialLevelGood", {}), int) and
            isinstance(player.get("socialXpBad", {}), (int, float)) and
            isinstance(player.get("socialLevelBad", {}), int)) or \
           (blank_allowed and 'user_object' not in save)


def get_dict(*args):
    return reduce((lambda a, b: a.get(b, {}) if isinstance(a.get(b, {}), dict) else {}), args)


class InvalidSaveException(Exception):
    """Exception when save is invalid while loading."""
    pass

