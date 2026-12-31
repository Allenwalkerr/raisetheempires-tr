import os
import sys
# the server modules live in sunucu/; empires-server.py stays at the top as the program to start
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "sunucu"))
import webbrowser
import functools
import pickle
from pathlib import Path
from urllib.parse import urlparse

import msgspec
from flask_session.base import MsgSpecSerializer

from quest_settings import quest_titles

os.environ["PBR_VERSION"] = '5.4.3'
if not os.environ.get('EDITOR'):
    os.environ["EDITOR"] = 'notepad'  # system specific!

import editor
from tendo import singleton
import init_settings as settings


if __name__ == '__main__':
    settings.read_ops()

if not settings.debug:
    me = singleton.SingleInstance()

if os.name == 'nt':
    os.system('color')

from save_engine import db, save_database_uri, log_path, lookup_objects_save_by_position, get_all_sessions, \
    store_session, validate_save, InvalidSaveException, set_crash_log, my_games_path, install_path, base_path, \
    move_nested_backups, list_backups, load_backup, convert_pickled_saves, defer_save_writes, backup_snapshot, \
    list_deleted_backups, load_deleted_backup, drop_backup, DELETE_BACKUP_MESSAGE, get_dict
from save_migration import migrate, is_0_08a_preview
from builtins import print
from time import sleep
from datetime import timedelta

from flask import Flask, render_template, send_from_directory, request, Response, make_response, redirect, g
try:
    from flask import safe_join # flask 2.1.0 : safe_join is removed, use werkzeug.utils.safe_join instead."
except ImportError:
    from werkzeug.utils import safe_join
from flask_session import Session
from flask.sessions import SessionInterface, SecureCookieSession
from pyamf import remoting
import pyamf

import client_patches
import event_buildings
import black_market
import pvp_immunity
import revive_allies
import titan_lab
import treasure_vault
import slot_machine
import bounty_center
import mayhem
import world_games
import le_factory
import defense_tower
import neighborhood
import bot_raids
import leaderboards
import occupation
import warehouses
import bot_empires
import megaseries
import mod_engine
import kayit_dosyasi
import quest_trees
from battle_engine import battle_complete_response, spawn_fleet, next_campaign_response, assign_consumable_response, \
    get_active_island_by_map, set_active_island_by_map, format_player_fleet, \
    cancel_unstarted_invasions, register_fleetname_fleet, get_last_fleet_name, is_shielded, decode_unit_count_list, \
    encode_unit_strings, get_survival_player_fleet, encode_unit_string, BattleContext, StaleBattleReference, revive_unit
from game_settings import get_zid, initial_island, random_image, randomReward, get_sessions_id, unlock_expansion, \
    lookup_wave, lookup_crew_template
import ipaddress
import threading #, webbrowaser
import pyamf.amf0
import pyamf.amf3
import json
import xml.etree.ElementTree as ET
from quest_engine import *
from state_machine import *
from logger import socketio, report_tutorial_step, report_world_log, report_other_log
import copy
import random
import secrets
from oyun_sayfasi import oyunun_resmi_mi, xp_araligi, sahne_duvari

try:
    from flask_compress import Compress
except ImportError as error:
    print("Warning: compression can't be initialized. Compression is disabled.", error)
    compression = False

# import logging.config

version = "0.08a.2026_08_13"
release_date = 'Friday, 24 February 2026'

COMPRESS_MIMETYPES = ['text/html', 'text/css', 'text/xml', 'application/json', 'application/javascript',
                      'application/x-amf']
COMPRESS_LEVEL = 6
COMPRESS_MIN_SIZE = 500

# starting seeds
rand_seed_w = 5445  # very random
rand_seed_z = 844

compress = Compress() if settings.compression else None
sess = Session()

# Requests for static game assets never use the save game, but a server side session is loaded from and
# written back to the database on every request. With a save of several MB that makes each image/swf
# request take up to a second and they queue up behind each other.
ASSET_PATH_PREFIXES = ("/img/", "/js/", "/css/", "/nullassets/", "/assets/", "/127.0.0.1", "/gameSettings.xml",
                       "/changelog.txt", "/favicon.ico", "/files/empire-s.assets.zgncdn.com/assets/109338/ZGame")


class AssetSkippingSessionInterface(SessionInterface):
    """Also lets one request at a time use a save game: the whole save is read when a request starts and written back
    when it ends, so a request that overlaps another (a page reload, a second tab, the save editor) would write the
    save as it was before the other one's changes."""
    def __init__(self, inner):
        self.inner = inner
        self.locks = {}
        self.locks_lock = threading.Lock()

    def __getattr__(self, name):
        return getattr(self.inner, name)

    def save_lock(self, session_id):
        """The lock of a save by its id in save.db: the lock of the requests that have its cookie."""
        prefix = getattr(self.inner, "key_prefix", "session:")
        key = session_id[len(prefix):] if session_id.startswith(prefix) else session_id
        with self.locks_lock:
            return self.locks.setdefault(key, threading.Lock())

    @staticmethod
    def is_asset(path):
        return path.startswith(ASSET_PATH_PREFIXES) and not path.endswith("gateway.php")  # Ruffle's gateway

    def open_session(self, app, request):
        if self.is_asset(request.path):
            return SecureCookieSession()
        if "save_lock" not in g:  # a request may open its save twice (Flask's test client does)
            with self.locks_lock:
                lock = self.locks.setdefault(request.cookies.get(app.config["SESSION_COOKIE_NAME"], ""),
                                             threading.Lock())
            lock.acquire()
            g.save_lock = lock  # released when the request is torn down, after the save is written
        return self.inner.open_session(app, request)

    def save_session(self, app, session, response):
        if self.is_asset(request.path):
            return
        self.inner.save_session(app, session, response)


start = datetime.now()
app_base_path = base_path()
app: Flask = Flask(__name__, root_path=app_base_path)


@app.teardown_request
def release_save_lock(error):
    lock = g.pop("save_lock", None)
    if lock is not None:
        lock.release()

print("Root folder", app.root_path)
print("Instance folder", app.instance_path)
app.config['SESSION_TYPE'] = 'sqlalchemy'
app.config['SQLALCHEMY_DATABASE_URI'] = save_database_uri(app.root_path, app.instance_path)
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False # Flask-SQLAlchemy has its own event notification system that gets layered on top of SQLAlchemy. To do this, it tracks modifications to the SQLAlchemy session. This option disables the modification tracking system.
app.config['SESSION_SQLALCHEMY'] = db
app.config['SESSION_COOKIE_HTTPONLY'] = False
# The save game is only ever used by this server's own pages and the game, so never send it along with requests
# started by other sites (e.g. <img src="http://127.0.0.1:5005/wipe_session"> on any page opened in the browser).
app.config['SESSION_COOKIE_SAMESITE'] = 'Strict'
#app.config['SESSION_SERIALIZATION_FORMAT '] = 'json' # flask-session uses msgspec by default now which makes it undepickleable
app.config['MAX_FORM_MEMORY_SIZE'] = 5 * 1024 * 1024  # 5 MB
app.permanent_session_lifetime = timedelta(weeks=520)

# Routes that change or replace the save game. They are plain links on this server's own pages, so a request
# coming from another site is never legitimate.
SAVE_CHANGING_PATH_PREFIXES = ("/wipe_session", "/list_session", "/gazillionaire", "/deprogress", "/seed/", "/patch/",
                               "/unlock_quest/", "/complete_quest/", "/remove_quest/", "/save-editor",
                               "/chooseavatar/", "/login.html", "/new.html")


def is_known_host(host):
    """Only an IP address or localhost: a web page that points its own domain name at this computer (DNS rebinding)
    must not reach the saves. The server can still be used on the local network by its IP address (SERVERS.md)."""
    host = host.rsplit(":", 1)[0] if not host.endswith("]") else host
    host = host.strip("[]")
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return host.lower() == "localhost"


class KnownHostsOnly:
    """is_known_host for everything the server answers, also the log page's Socket.IO, which Flask-SocketIO answers
    before Flask sees the request."""
    def __init__(self, wsgi_app):
        self.wsgi_app = wsgi_app

    def __call__(self, environ, start_response):
        host = environ.get("HTTP_HOST") or environ.get("SERVER_NAME", "")
        if not is_known_host(host):
            print("Blocked request for host", host)
            start_response("403 Forbidden", [("Content-Type", "text/plain")])
            return [b"Unknown host"]
        return self.wsgi_app(environ, start_response)


@app.before_request
def reject_unknown_hosts():
    if not is_known_host(request.host):
        print("Blocked request for host", request.host)
        return "Unknown host", 403


@app.before_request
def reject_cross_site_save_changes():
    if request.path.startswith(SAVE_CHANGING_PATH_PREFIXES):
        source = request.headers.get("Origin") or request.headers.get("Referer")
        if source and urlparse(source).netloc != request.host:
            print("Blocked cross-site request to", request.path, "from", source)
            return "Cross-site request blocked", 403


MIN_ADMIN_ID = -1
STEELE_ID = -1
MAX_ADMIN_ID = 123

@app.route("/")
def index():
    return render_template("index.html", version=version, release_date=release_date, duvar=sahne_duvari())


@app.route("/home.html")
def home():
    print("home")
    if not validate_save(session, True):
        print("Invalid save game")
        return make_response(redirect('/save-editor')) #todo disable save editor toggle?
    saves = get_saves()
    return render_template("home.html", time=datetime.now().timestamp(), zid=str(get_zid()),
                           version=version,
                           allies=script_json(get_allies_friend(saves)),
                           app_friends=script_json(get_allies_id(saves)),
                           worldname=session['user_object']["userInfo"]["worldName"] if 'user_object' in session else "Emperor",
                           picture=get_avatar_pic(),
                           dropdown_items=get_sessions_dropdown_info(saves),
                           motd=get_motd(),
                           **game_page_header(saves)
                           )

@app.route("/ruffle.html")
def ruffle():
    print("ruffle")
    if not validate_save(session, True):
        print("Invalid save game")
        return make_response(redirect('/save-editor')) #todo disable save editor toggle?
    saves = get_saves()
    return render_template("ruffle.html", time=datetime.now().timestamp(), zid=str(get_zid()),
                           version=version,
                           allies=script_json(get_allies_friend(saves)),
                           app_friends=script_json(get_allies_id(saves)),
                           worldname=session['user_object']["userInfo"]["worldName"] if 'user_object' in session else "Emperor",
                           picture=get_avatar_pic(),
                           dropdown_items=get_sessions_dropdown_info(saves),
                           motd=get_motd(),
                           **game_page_header(saves)
                           )

def script_json(value):
    """JSON for inside a <script>: a world name with </script> in it must not end the script."""
    return json.dumps(value, default=lambda o: '<not serializable>', sort_keys=False, indent=2).replace("<", "\\u003c")


def get_allies_friend(saves):
    return [ally["friend"] for ally in allies.values()
            if "friend" in ally and ally["friend"] and ally["neighbor"]] + get_sessions_friends(saves)


def get_suggested_friends():
    return [ally["friend"] for ally in allies.values()
            if "friend" in ally and ally["friend"] and not ally["neighbor"]]


def get_allies_id(saves):
    return [ally["appFriendId"] for ally in allies.values()
            if "appFriendId" in ally and ally["appFriendId"] is not None] + get_sessions_id(saves)


def get_allies_info(saves):
    return [ally["info"] for ally in allies.values() if ally["info"] and ally.get("neighbor")] + get_sessions_info(saves)


@app.route("/nodebug.html")
def no_debug():
    print("no debug page")
    if not validate_save(session, True):
        print("Invalid save game")
        return make_response(redirect('/save-editor')) #todo disable save editor toggle?
    saves = get_saves()
    return render_template("nodebug.html", time=datetime.now().timestamp(), zid=str(get_zid()),
                           version=version,
                           allies=script_json(get_allies_friend(saves)),
                           app_friends=script_json(get_allies_id(saves)),
                           worldname=session['user_object']["userInfo"]["worldName"] if 'user_object' in session else "Emperor",
                           picture=get_avatar_pic(),
                           dropdown_items=get_sessions_dropdown_info(saves),
                           motd=get_motd(),
                           **game_page_header(saves)
                           )


@app.route("/wipe_session", methods=['GET', 'POST'])
def wipe_session():
    if request.method != 'POST':
        return redirect('/save-editor')  # only the confirmed form (POST) deletes; a link or an image never does
    if 'user_object' in session:
        # kept in backups.db under the save's id, the save editor offers it again (list_deleted_backups)
        create_backup(DELETE_BACKUP_MESSAGE)
    session.clear()
    response = make_response(redirect('/login.html'))
    # response.set_cookie('session', '', expires=0)
    return response


# @app.route("/switch-session/session-id/<session_id>", methods=['GET', 'POST'])
# def switch_session(session_id):
#     response = make_response(redirect('/home.html'))
#     #session.sid = session_id.split(":")[1]
#     #response.set_cookie('sessions3', session_id.split(":")[1], max_age=60*60*24*365*2)
#     return response


@app.route("/list_session", methods=['GET', 'POST'])
def list_session():
    response = get_sessions_dropdown_info(get_saves())

    dump = json.dumps(response,
                      default=lambda o: '<not serializable>', sort_keys=False, indent=2)
    return dump


def get_sessions_dropdown_info(saves):
    if saves:
        response = [{
            "session_id": save['session_id'],
            "uid": save['user_object']["userInfo"]["player"]["uid"],
            "world_name": save['user_object']["userInfo"]["worldName"],
            "level": save['user_object']["userInfo"]["player"]["level"],
            "xp": save['user_object']["userInfo"]["player"]["xp"],
            "profilePic": "img/avatars/" + (save['profilePic'] if 'profilePic' in save and save['profilePic'] is not None else "blank.png"),
        } for save in saves if validate_save(save)]
    else:
        response = []
    return response

def get_sessions_info(saves):
    if saves:
        response = [{
            "uid": save['user_object']["userInfo"]["player"]["uid"],
            "resource": save['user_object']["userInfo"]["player"]["playerResourceType"],
            "coins": save['user_object']["userInfo"]["world"]['resources']["coins"],
            "xp": save['user_object']["userInfo"]["player"]["xp"],
            "level": save['user_object']["userInfo"]["player"]["level"],
            "socialXpGood": save['user_object']["userInfo"]["player"]["socialXpGood"],
            "socialLevelGood": save['user_object']["userInfo"]["player"]["socialLevelGood"],
            "socialXpBad": save['user_object']["userInfo"]["player"]["socialXpBad"],
            "socialLevelBad": save['user_object']["userInfo"]["player"]["socialLevelBad"],
            "profilePic": "img/avatars/" + (save['profilePic'] if 'profilePic' in save and save['profilePic'] is not None else "blank.png"),
            "dominanceRank": 1,
            "pvpNumOccupiers": len([k for k in get_dict(save, "user_object", "pvp", "invaders") if k != "pve"]),
            "pvpNumOccupiersNotDefended": len([k for k in get_dict(save, "user_object", "pvp", "invaders") if k != "pve"]),
            "pvpInfo": get_dict(save, "user_object", "pvp", "invaders").get("u" + str(get_zid())),
            "tending": {
                "actions": 3
            }
        } for save in saves if validate_save(save) and save['user_object']["userInfo"]["player"]["level"] >= -6]
    else:
        response = []
    return response


@app.route("/gazillionaire", methods=['GET', 'POST'])
def more_money():
    if 'user_object' in session:
        create_backup("gazillionaire cheat")
        player = session['user_object']["userInfo"]["player"]
        player['cash'] += 10000
        session['saved'] = str(session.get('saved', "")) +  "gazillionaire"
        response = make_response(redirect('/home.html'))
        return response
    else:
        return ("Nope! You don't have a game session yet", 403)


@app.route("/deprogress", methods=['GET', 'POST'])
def deprogress_battle_map():
    if 'user_object' in session:
        # player = session['user_object']["userInfo"]["player"]
        campaign = session['user_object']['userInfo']['world']['campaign']
        # if map_name not in campaign['active'].keys():
        #     campaign['active'][map_name] = {"status": 0, "fleets": []}
        list = sorted(campaign['active'].keys())

        map, island = get_active_island_by_map(list[-1])

        create_backup("before deprogress battle map " + str(island+1) + "=>" + str(island))
        session['saved'] = str(session.get('saved', "")) + "deprogress"
        if island <= 0:
            del campaign['active'][map]
            deprogress_battle_map()
        else:
            set_active_island_by_map(map, island - 1)
        response = make_response(redirect('/home.html'))
        return response
    else:
        return ("Nope! You don't have a game session yet", 403)


@app.route("/seed/w/<int:w>/z/<int:z>", methods=['GET', 'POST'])
def change_seed(w, z):
    if 'user_object' in session:
        create_backup("seed")
        world = session['user_object']["userInfo"]["world"]
        prev_seed = str(world["randSeedW"]) + ', ' + str(world["randSeedZ"])
        world["randSeedW"] = w
        world["randSeedZ"] = z
        print("Seed change", prev_seed, "=>", str(world["randSeedW"]) + ', ' + str(world["randSeedZ"]))

        session['saved'] = str(session.get('saved', "")) +  "seed"
        response = make_response(redirect('/home.html'))
        return response
    else:
        return ("Nope! You don't have a game session yet", 403)


@app.route("/patch/<path:path>/empty-dict", methods=['GET', 'POST'])
def patch_user_empty_dict(path):
    return patch_user(path, {})


@app.route("/patch/<path:path>/empty-list", methods=['GET', 'POST'])
def patch_user_empty_list(path):
    return patch_user(path, [])


@app.route("/patch/<path:path>/none", methods=['GET', 'POST'])
def patch_user_dict(path):
    return patch_user(path, None)


@app.route("/patch/<path:path>/int/<int:value>", methods=['GET', 'POST'])
@app.route("/patch/<path:path>/string/<value>", methods=['GET', 'POST'])
def patch_user(path, value):
    if 'user_object' in session:
        if path.split('/')[0] not in ("saved", "original_save_version"):
            create_backup("patch")
            dictionary = session
            for p in path.split('/')[:-1]:
                dictionary = dictionary[p]

            dictionary[path.split('/')[-1]] = value

            session['saved'] = str(session.get('saved', "")) + "patch"
            response = make_response(redirect('/home.html'))
            return response
        else:
            return ("Nope! Disallowed patch root", 403)
    else:
        return ("Nope! You don't have a game session yet", 403)


@app.route("/patch/<path:path>/list/index/<int:i>/int/<int:value>", methods=['GET', 'POST'])
@app.route("/patch/<path:path>/list/index/<int:i>/string/<value>", methods=['GET', 'POST'])
def patch_user_list(path, i, value):
    if 'user_object' in session:
        if path.split('/')[0] not in ("saved", "original_save_version"):
            create_backup("patch")
            dictionary = session
            for p in path.split('/'):
                dictionary = dictionary[p]

            dictionary[i] = value

            session['saved'] = str(session.get('saved', "")) + "patch"
            response = make_response(redirect('/home.html'))
            return response
        else:
            return ("Nope! Disallowed patch root", 403)
    else:
        return ("Nope! You don't have a game session yet", 403)


@app.route("/unlock_quest/<value>", methods=['GET', 'POST'])
def unlock_quest(value):
    if 'user_object' in session:
        create_backup("Unlocked quest " + value)
        new_quests=[]
        meta = {}
        new_quest_with_sequels(value, new_quests, meta, force=True)
        merge_quest_progress(new_quests, session['quests'], "session quest")
        session['saved'] = str(session.get('saved', "")) + "unlock"

        response = make_response(redirect('/home.html'))
        return response
    else:
        return ("Nope! You don't have a game session yet", 403)


@app.route("/complete_quest/<value>", methods=['GET', 'POST'])
def complete_quest(value):
    if 'user_object' in session:
        create_backup("Complete quest " + value)
        new_quests=[]
        meta = {}
        handle_quest_progress(meta, progress_quest(value))
        session['saved'] = str(session.get('saved', "")) + "complete"

        response = make_response(redirect('/home.html'))
        return response
    else:
        return ("Nope! You don't have a game session yet", 403)


@app.route("/remove_quest/<value>", methods=['GET', 'POST'])
def remove_quest(value):
    if 'user_object' in session:
        create_backup("Remove quest " + value)
        session['quests'] = [e for e in session['quests'] if e["name"] != value]
        session['saved'] = str(session.get('saved', "")) + "remove"

        response = make_response(redirect('/home.html'))
        return response
    else:
        return ("Nope! You don't have a game session yet", 403)


@app.route("/save-editor", methods=['GET'])
def save_editor():
    if move_nested_backups(session):
        session.modified = True
    backups = [format_backup_message(info) for _, info in list_backups(session)]
    print("Backups present", len(backups))
    deleted_backups = [(backup_id, format_backup_message(info)) for backup_id, info in list_deleted_backups()]

    incomplete_quests = [e["name"] for e in session.get('quests', []) if e["complete"] == False]
    complete_quests = [e["name"] for e in session.get('quests', []) if e["complete"]]

    valid = validate_save(session, False)
    return render_template("save-editor.html", duvar=sahne_duvari(), version=version,
                           baslik=game_page_header([])["baslik"] if valid else None,
                           kaynaklar=get_dict(session, 'user_object', 'userInfo', 'world', 'resources'),
                           oyuncu=get_dict(session, 'user_object', 'userInfo', 'player'), savegame=json.dumps(
        {
            'user_object': session['user_object'] if 'user_object' in session else None,
            'profilePic': session['profilePic'] if 'profilePic' in session else None,
            'quests': session['quests'] if 'quests' in session else None,
            'battle': session['battle'] if 'battle' in session else None,
            'last_battle': session['last_battle'] if 'last_battle' in session else None,
            'fleets': session['fleets'] if 'fleets' in session else None,
            'population': session['population'] if 'population' in session else None,
            'saved': session['saved'] if 'saved' in session else None,
            'save_version': session['save_version'] if 'save_version' in session else None,
            'original_save_version': session['original_save_version'] if 'original_save_version' in session else None,
        }, default=lambda o: '<not serializable>', sort_keys=False, indent=2), uid=get_zid(), backups=backups,
                           deleted_backups=deleted_backups,
                           valid=valid,
                           quest_names={q: v for q, v in quest_titles.items() if q not in complete_quests and q not in incomplete_quests},
                           incomplete_quest_names={q: v for q, v in quest_titles.items() if q in incomplete_quests},
                           complete_quest_names={q: v for q, v in quest_titles.items() if q in complete_quests}
                           )


@app.route("/save-editor", methods=['POST'])
def save_savegame():
    print("Going to save:")
    undeletes = [key[8:] for key in request.form.keys() if key.startswith("undelete")]
    restores = [int(key[7:]) for key in request.form.keys() if key.startswith("restore")]
    undeleted_backup_id = None

    if undeletes:
        undeleted_backup_id = int(undeletes[0]) if undeletes[0].isdigit() else None
        save_game = load_deleted_backup(undeleted_backup_id)
        if save_game is None:
            return ("Backup not found", 404)
        print("restoring the backup of a deleted save game")
        message = "Restored after deleting the save game"
    elif restores:
        if move_nested_backups(session):
            session.modified = True
        backup_ids = [backup_id for backup_id, _ in list_backups(session)]
        if restores[0] >= len(backup_ids):
            return ("Backup not found", 404)
        save_game = load_backup(session, backup_ids[restores[0]])
        print("restoring backup")
        message = "Revert to backup \"" + format_backup_message(save_game) + "\""
    else:
        try:
            save_game = json.loads(request.form['savegame'])
        except (KeyError, ValueError):
            return "Not saved: the save game is not valid JSON", 400
        message = "before " + str(request.form.get("message"))
    if not isinstance(save_game, dict):
        return "Not saved: the save game is not valid (not an object)", 400

    print(repr(save_game))
    # check everything before writing anything, so a wrong edit can't leave the save half new and half old
    if not isinstance(save_game.get('quests'), list) or not validate_save(save_game):
        return "Not saved: the save game is not valid (user_object or quests is wrong or missing)", 400

    whole_save = bool((undeletes or restores) and save_game.get('whole_save'))  # see whole_save_snapshot
    create_backup(message, whole_save_snapshot() if whole_save else None)
    if whole_save:
        session.clear()
        session.update({k: v for k, v in save_game.items() if k not in ('whole_save', 'replaced_on', 'message')})
        session['saved_on'] = datetime.now().timestamp()
    session['saved'] = str(session.get('saved', "")) + "edit"
    session['user_object'] = save_game['user_object']
    if 'profilePic' in session and 'profilePic' in save_game :
        session['profilePic'] = save_game['profilePic']
    else:
        pass
    session['quests'] = save_game['quests']
    session['battle'] = save_game.get('battle')  # an older backup may not have these
    session['fleets'] = save_game.get('fleets')
    session['population'] = save_game.get('population')
    session['save_version'] = save_game.get('save_version')
    if undeleted_backup_id is not None:
        drop_backup(undeleted_backup_id)  # the save is alive again, it is no longer a deleted one

    response = make_response(redirect('/home.html'))
    return response
    # return ('', 400)


@app.route("/save-editor/indir", methods=['GET'])
def download_save():
    """The whole save game as a file (kayit_dosyasi), to play on with it on another computer."""
    if 'user_object' not in session or not validate_save(session):
        return "İndirilecek geçerli bir kayıt yok.", 404
    now = datetime.now()
    response = Response(kayit_dosyasi.dosya_yap(session, now), mimetype="application/octet-stream",
                        headers={"Cache-Control": "no-store"})
    response.headers.set("Content-Disposition", "attachment", filename=kayit_dosyasi.dosya_adi(session, now))
    return response


def whole_save_snapshot():
    """A backup snapshot of the whole save game, for when all of it is replaced: an ordinary backup (backup_snapshot)
    leaves out the avatar, the Mech Lab and others, which would stay the other save's after a restore."""
    save = {k: v for k, v in session.items() if k not in kayit_dosyasi.KAYIT_DISI}
    return copy.deepcopy(dict(save, whole_save=True))


@app.route("/save-editor/yukle", methods=['POST'])
def upload_save():
    """A file of download_save: replaces this save game (backed up first), or with the field "yeni" (the login page)
    becomes a new empire next to the saves that are here."""
    upload = request.files.get("dosya")
    try:
        save_game = kayit_dosyasi.dosya_oku(upload.read(kayit_dosyasi.EN_BUYUK_DOSYA + 1) if upload else b"", version,
                                            decode_objects)
    except kayit_dosyasi.KayitDosyasiHatasi as error:
        return "Yüklenmedi, kayıtlarınıza dokunulmadı: " + str(error), 400

    if request.form.get("yeni"):
        session.sid = secrets.token_urlsafe(32)  # the save this browser had open stays in save.db as it is
    elif 'user_object' in session:
        create_backup("before loading a save file", whole_save_snapshot())
    session.clear()
    session.update(save_game)
    session['saved_on'] = datetime.now().timestamp()
    # the uid comes from the session id (get_zid): with the file's own, a save loaded next to its original would be
    # taken for the same player in the lists of saves until its first login
    session['user_object']["userInfo"]["player"]["uid"] = get_zid()
    return redirect('/home.html')


def format_backup_message(backup):
    return datetime.fromtimestamp(backup.get('saved_on') or 0).strftime("%d %b %Y %H:%M:%S") + ' - ' \
           + datetime.fromtimestamp(backup.get('replaced_on') or 0).strftime("%d %b %Y %H:%M:%S") + ' @' \
           + str(backup.get('save_version', 'UNKNOWN VERSION')) + ' ' \
           + str(backup.get("message", ""))


@app.route("/127.0.0.1record_stats.php", methods=['GET', 'POST'])
def record_stats():
    return ('', 204)


@app.route("/files/empire-s.assets.zgncdn.com/assets/109338/ZGame.109338.swf")
def flashFile():
    # return send_from_directory_mod("assets", "ZGame.109338.swf")
    response = send_from_directory_mod("assets", "ZGame.109338_tracer2.swf", conditional=False)  # regular one
    if isinstance(response, Response):
        response.direct_passthrough = False
        response = response.get_data()
    return Response(client_patches.patch_client(response), mimetype="application/x-shockwave-flash",
                    headers={"Cache-Control": "no-cache"})
    # return send_from_directory_mod("assets", "ZGame.109338_tracer2a.swf")  # with extra debug logging


@app.route("/gameSettings.xml")
@app.route("/127.0.0.1gameSettings.xml")  # Ruffle (absolute app_url)
def game_settings_file():
    # return send_from_directory_mod("assets/32995", "gameSettings.xml")
    # return send_from_directory_mod("assets/32995", "gameSettings.xml")
    # return send_from_directory_mod("assets/29oct2012", "gameSettings.xml")
    # return send_from_directory_mod("assets/29oct2012", "gameSettings_placeholders.xml")
    # mini series buildings need free spots on the player's island, see quest_trees.remember_hook_spots
    spots = quest_trees.remembered_hook_spots()
    xml = served_text("assets/29oct2012", "gameSettings_with_fixes.xml")
    xml = quest_trees.patch_settings_xml(xml, spots)
    # parts events need their dates and some replaced assets, see event_buildings
    xml = event_buildings.patch_settings_xml(xml, event_buildings.served_event())
    xml = leaderboards.patch_settings_xml(xml)
    return Response(xml, mimetype="text/xml", headers={"Cache-Control": "no-store"})


@app.route("/127.0.0.1en_US.xml")
def en_us_file():
    # return send_from_directory_mod("assets/32995", "en_US.xml")
    return send_from_directory_mod("assets/29oct2012", "en_US.xml")


@app.route("/127.0.0.1questSettings.xml")
def quest_settings_file():
    xml = event_buildings.patch_quest_xml(served_text("assets/29oct2012", "questSettings_with_fixes.xml"),
                                          event_buildings.served_event())
    return Response(xml, mimetype="text/xml", headers={"Cache-Control": "no-store"})

@app.route("/releases.html")
def releases():
    return render_template("releases.html", version=version, duvar=sahne_duvari())

@app.route("/friends.html")
def friends_page():
    saves = get_saves()
    return render_template("friends.html", version=version, release_date=release_date, dropdown_items=get_sessions_dropdown_info(saves), zid=str(get_zid()),
                           duvar=sahne_duvari())

@app.route("/login.html")
def login_page():
    saves = get_saves()
    return render_template("login.html", version=version, release_date=release_date, dropdown_items=get_sessions_dropdown_info(saves),
                           duvar=sahne_duvari())

def get_avail_avatars():
    # list(set([u for u in fetch_urls() if u.endswith('.png')]))
    # return avatar_file_names in os.walk(os.path.join(my_games_path() ,"templates/img"))
    # TODO
    avatar_list = ["2_PincusCP_100.png",
                    "4_NavyCP_04_100.png",
                    "5_NavyCP_03_100.png",
                    "6_NavyCP_02_100.png",
                    "7_NavyCP_01_100.png",
                    "8_HansCP_100.png",
                    "9_ArtCP_100.png",
                    "10_ArmyCP_04_100.png",
                    "11_ArmyCP_03_100.png",
                    "12_ArmyCP_02_100.png",
                    "13_ArmyCP_01_100.png",
                    "14_AirForceCP_04_100.png",
                    "15_AirForceCP_03_100.png",
                    "16_AirForceCP_02_100.png",
                    "17_AirForceCP_01_100.png"]
    return avatar_list

def get_avail_motds():
    # return avatar_file_names in os.walk(os.path.join(my_games_path() ,"templates/img/motds"))
    # TODO
    motds = [
        "Loading_BattleBlitz.png",
        "MOTD_AssailantAmbush01.png",
        "MOTD_BlazingInferno02.png",
        "MOTD_BlazingInferno03.png",
        "MOTD_BlazingInferno07.png",
        "MOTD_BlueBarrage11.png",
        "MOTD_BlueBarrage3.png",
        "MOTD_BlueBarrage6.png",
        "MOTD_BlueBarrage8.png",
        "MOTD_BlueBarrage9.png",
        "MOTD_BuildableAmityNavalStation.png",
        "MOTD_BuildableCompCenter.png",
        "MOTD_BuildableDeco_01.png",
        "MOTD_BuildableDeco_02.png",
        "MOTD_BuildableFarmCamp.png",
        "MOTD_BuildableLighthouse.png",
        "MOTD_BuildableNeighborhood.png",
        "MOTD_Campaign02Part01.png",
        "MOTD_CommandoDamageAcademy.png",
        "MOTD_DangerousDeployments3.png",
        "MOTD_DecoBuildableCyberWarfare.png",
        "MOTD_DecoDogPark.png",
        "MOTD_DooberDrop.png",
        "MOTD_ElementZCollider.png",
        "MOTD_Espionage_HQ.png",
        "MOTD_FactoryRefresh.png",
        "MOTD_FierceFighters2.png",
        "MOTD_FrenchXMilitaryCenter.png",
        "MOTD_MGS_02.png",
        "MOTD_MGS_03.png",
        "MOTD_MGS_04.png",
        "MOTD_MS_036.png",
        "MOTD_MS_038.png",
        "MOTD_MS_040.png",
        "MOTD_MS_041.png",
        "MOTD_MS_042.png",
        "MOTD_MS_043.png",
        "MOTD_MS_044_03.png",
        "MOTD_MS_045_02.png",
        "MOTD_MS_046_03.png",
        "MOTD_MS_047_03.png",
        "MOTD_MS_050_02.png",
        "MOTD_MenacingMarines01.png",
        "MOTD_MiniGame.png",
        "MOTD_OreMine.png",
        "MOTD_Parliament.png",
        "MOTD_PotOfOre.png",
        "MOTD_QuestBuildableStatue.png",
        "MOTD_Research_1_1.png",
        "MOTD_SovereignSentinels01.png",
        "MOTD_SovereignSentinels04.png",
        "MOTD_SurvivalModeRefresh02.png",
        "MOTD_Tier08.png",
        "MOTD_TierSurfacing.png",
        "MOTD_VRTrainingSimulator.png",
        "MOTD_VeteranWarriors01.png",
        "MOTD_WorldGames.png",
        "MOTD_LightningDeal01.png",
        "MOTD_LightningDeal02.png",
        "MOTD_LightningDeal03.png",
        "MOTD_LightningDeal04.png",
        "MOTD_LightningDeal05.png",
        "MOTD_LightningDeal06.png",
        "MOTD_LightningDeal07.png",
        "MOTD_LightningDeal08.png",
        "MOTD_LightningDeal09.png",
        "MOTD_LightningDeal10.png",
        "MOTD_LightningDeal11.png",
        "MOTD_LightningDeal12.png",
        "MOTD_LightningDeal13.png",
        "MOTD_LightningDeal14.png",
        "MOTD_LightningDeal15.png",
        "MOTD_LightningDeal16.png",
        "MOTD_LightningDeal17.png",
        "MOTD_LightningDeal18.png",
        "MOTD_LightningDeal19.png",
        "MOTD_LightningDeal20.png",
        "MOTD_LightningDeal21.png",
        "MOTD_LightningDeal22.png",
        "MOTD_LightningDeal25.png",
        "MOTD_LightningDeal28.png",
        "MOTD_LightningDeal29.png",
        "MOTD_LightningDeal30.png",
        "MOTD_LightningDeal31.png",
        "MOTD_LightningDeal32.png",
        "MOTD_LightningDeal33.png",
        "MOTD_LightningDeal34.png",
        "MOTD_Agents_of_Terror.png",
        "MOTD_Alcatraz.png",
        "MOTD_Battleship_Bounty.png",
        "MOTD_Black_Gold_Rush.png",
        "MOTD_Blazing_Inferno_1.png",
        "MOTD_Blazing_Inferno_10.png",
        "MOTD_Blazing_Inferno_4.png",
        "MOTD_Blazing_Inferno_5.png",
        "MOTD_Blazing_Inferno_6.png",
        "MOTD_Blazing_Inferno_8.png",
        "MOTD_Blazing_Inferno_9.png",
        "MOTD_BuildableMechResearch.png",
        "MOTD_Crisis_on_Mercadia.png",
        "MOTD_Cyclone_Power.png",
        "MOTD_Deep_Sea_Discord.png",
        "MOTD_Democracy_by_Warfare.png",
        "MOTD_ElementZ.png",
        "MOTD_FightingTitan.png",
        "MOTD_Fissile_Mission.png",
        "MOTD_Furious_Five_1.png",
        "MOTD_Furious_Five_2.png",
        "MOTD_Furious_Five_3.png",
        "MOTD_Furious_Five_4.png",
        "MOTD_Future_Fleet_Week.png",
        "MOTD_Lucky_Shot_Raffle_Mini-Game.png",
        "MOTD_Madman_Menace.png",
        "MOTD_MechLab.png",
        "MOTD_Menacing_Mercenaries_2.png",
        "MOTD_Nuts_and_Bolts.png",
        "MOTD_Operation_Arctic_Blast.png",
        "MOTD_Out_of_Thin_Air.png",
        "MOTD_Pillage_and_Plunder.png",
        "MOTD_Race_against_Time.png",
        "MOTD_Stolen_AI.png",
        "MOTD_The_Missing_Plans.png",
        "MOTD_Tyrants_and_Assassins.png",
        "MOTD_White_Sabres_1.png",
        "MOTD_White_Sabres_2.png",
        "MOTD_White_Sabres_3.png",
        "MOTD_White_Sabres_4.png",
        "MOTD_Wrath_of_the_Titans_II.png",
        "MOTD_AirForceStorage_01.png",
        "MOTD_ArmyStorage_01.png",
        "MOTD_ElementZRegenerator.png",
        "MOTD_GoldUnits.png",
        "MOTD_HeavenlyRulersPalace.png",
        "MOTD_NavalStorage_01.png",
        "MOTD_SurvivalMode.png",
        "MOTD_World_Domination.png"
    ]
    return motds

@app.route("/new.html")
def new_player_page():
    saves = get_saves()
    return render_template("new.html", version=version, release_date=release_date, avatars=get_avail_avatars(), duvar=sahne_duvari())

@app.route("/chooseavatar/<path:path>", methods=['GET', 'POST'])
def choose_avatar(path):
    avatar = path
    session['profilePic'] = avatar
    response = make_response(redirect('/home.html'))
    return response

def get_avatar_pic():
    avatar_pic = "img/avatars/" + (session['profilePic'] if 'profilePic' in session and session['profilePic'] is not None else "blank.png")
    return avatar_pic

def get_motd():
    # only the pictures that are the game's own files (oyun_sayfasi.oyunun_resmi_mi); all of them if none is found (no assets/)
    motds = [m for m in get_avail_motds() if oyunun_resmi_mi(os.path.join(app_base_path, "templates", "img", "motds", m))]
    motd = "img/motds/" + random.choice(motds or get_avail_motds())
    return motd


def game_page_header(saves):
    """The game page's header (templates/oyun_cerceve.html): the empire's name, level and XP bar, and the other
    empires to switch to. A new player has no save yet (validate_save allows it; the client starts one): level 1."""
    user_info = session['user_object']["userInfo"] if 'user_object' in session else None
    player = user_info["player"] if user_info else {"level": 1, "xp": 0}
    zid = int(get_zid())
    return {
        "baslik": {"ad": user_info["worldName"] if user_info else "Yeni imparatorluk", "seviye": player["level"],
                   "xp": xp_araligi(player["level"], player["xp"])},
        "diger_kayitlar": [k for k in get_sessions_dropdown_info(saves) if k["uid"] != zid],
        "duvar": sahne_duvari(),
    }

@app.route("/changelog.txt")
def change_log():
    return render_template("changelog.txt")

@app.route("/img/<path:path>")
def template_img(path):
    return send_from_directory_mod("templates/img", path)

@app.route("/js/<path:path>")
def template_js(path):
    return send_from_directory_mod("templates/js", path)

@app.route("/css/<path:path>")
def template_css(path):
    return send_from_directory_mod("templates/css", path)

# Screens missing from the assets we have, shown with one that the client uses the same way
ASSET_STAND_INS = {"displays/dialogs/MechLabName.swf": "displays/dialogs/PU_NameNation.swf",  # both are a NamePopup
                   # the Parliament's rebuild crew popup: both are the background of a CrewResizablePopUp
                   "displays/dialogs/IslandMayhemCrew.swf": "displays/dialogs/PU_Crew_ZElement.swf",
                   # the World Games window of the last days: the same code runs with either swf (see world_games.py)
                   "displays/dialogs/PU_WorldGamesFinalDialog.swf": "displays/dialogs/PU_WorldGamesMain.swf",
                   # the parts window of the Neighborhood (BB25/BB26 buildingPartsDialog): another building's art, the
                   # same PartsGather dialog class (see neighborhood.py)
                   "displays/dialogs/PU_NeighborhoodParts.swf": "displays/dialogs/WeaponCenter_PartsGather.swf"}


@app.route('/nullassets/<path:path>')
def send_sol_assets(path):
    return send_from_directory_mod('assets/sol_assets_octdict/assets', ASSET_STAND_INS.get(path, path))

@app.route('/assets/<path:path>')
def send_sol_assets_alternate(path):
    return send_from_directory_mod('assets/sol_assets_octdict/assets', ASSET_STAND_INS.get(path, path))


def send_from_directory_mod(directory, filename, **options):
    absolute_directory = os.path.join(install_path(), directory)
    path = safe_join(os.fspath(absolute_directory), os.fspath(filename))
    print(path)
    mod_path = Path(directory, filename).as_posix()  # mods are keyed relative to the install folder

    return mod_engine.mod.get(mod_path)() if mod_path in mod_engine.mod else send_from_directory(absolute_directory, filename, **options)


def served_text(directory, filename):
    """The text of a file as it is served, with mods: a mod gives bytes or (an xmldiff) text, not a Response."""
    response = send_from_directory_mod(directory, filename, conditional=False)
    if isinstance(response, Response):
        response.direct_passthrough = False
        return response.get_data(as_text=True)
    return response.decode("utf-8") if isinstance(response, bytes) else response


def transactional_session(view):
    """The client sends several calls per request. If one of them fails, the error page is returned but the session
    was still saved with the changes of the calls before it, so client and server got out of sync. Restore the
    session to how it was before the request instead."""
    @functools.wraps(view)
    def wrapper(*args, **kwargs):
        try:
            snapshot = pickle.dumps(dict(session), pickle.HIGHEST_PROTOCOL)
        except Exception as error:
            print("WARNING: could not snapshot the session:", error)
            snapshot = None
        try:
            return view(*args, **kwargs)
        except Exception:
            if snapshot is not None:
                session.clear()
                session.update(pickle.loads(snapshot))
                print("Request failed, the save game was restored to its state before the request")
            raise
    return wrapper


def dense_arrays(value):
    """Ruffle sends AS3 arrays as AMF0 ECMA arrays (keys 0..n-1); Flash sends strict arrays (lists). Make lists.
    An undefined value becomes None: the save game can not store it."""
    if value is pyamf.Undefined:
        return None
    if isinstance(value, pyamf.MixedArray):
        if all(str(k).isdigit() for k in value) and sorted(int(k) for k in value) == list(range(len(value))):
            return [dense_arrays(value[k]) for k in sorted(value, key=int)]
        for k in value:
            value[k] = dense_arrays(value[k])
    elif isinstance(value, list):
        value[:] = [dense_arrays(v) for v in value]
    elif isinstance(value, dict):
        for k in value:
            value[k] = dense_arrays(value[k])
    return value


@app.route('/files/empire-s.assets.zgncdn.com/assets/109338/127.0.0.1flashservices/gateway.php', methods=['POST'])
@app.route('/127.0.0.1flashservices/gateway.php', methods=['POST'])  # Ruffle needs an absolute app_url
@transactional_session
def post_gateway():
    print("Gateway:")
    print(repr(request))
    # print("Data:")
    # print(request.data)
    resp_msg = remoting.decode(request.data)
    # print(resp_msg.headers)
    print(resp_msg.bodies)
    # print(resp_msg.bodies[0])

    resps = []
    resp_msg.bodies[0][1].body = dense_arrays(resp_msg.bodies[0][1].body)
    for reqq in resp_msg.bodies[0][1].body[1]:
        resps.append(guarded_call(reqq, resp_msg.bodies[0][0]))

    emsg = {
        "serverTime": datetime.now().timestamp(),
        "errorType": 0,
        "data": resps
    }

    req = remoting.Response(emsg)
    ev = remoting.Envelope(pyamf.AMF0)
    ev[resp_msg.bodies[0][0]] = req
    #  print(ev.headers)
    # print(ev.bodies)

    ret_body = remoting.encode(ev, strict=True, logger=True).getvalue()  # .read()
    # print(ret_body)
    return Response(ret_body, mimetype='application/x-amf')

    # return ('', 204)


# errorType of a call that failed on the server: not Transaction.NO_ERROR, RETRY_TRANSACTION (28) or FORCE_RELOAD (29),
# so the client gives the answer to that call's transaction (onFault) and goes on with the rest of the batch
CALL_FAILED = 100
# calls whose changes are no points on the leaderboards: the login
NOT_COUNTED = ('UserService.initUser',)


def guarded_call(reqq, batch_id):
    """The answer to one call of a batch. If the call fails, only its own changes to the save game are undone and the
    client gets an error for that call alone: the other calls of the batch are kept and the client stays in sync
    (a failed batch is sent again and again, and then the client stops talking to the server)."""
    try:
        snapshot = pickle.dumps(dict(session), pickle.HIGHEST_PROTOCOL)
    except Exception as error:
        print("WARNING: could not snapshot the session:", error)
        snapshot = None
    try:
        with defer_save_writes():
            before = leaderboards.totals()
            response = call_response(reqq, batch_id)
            if reqq.functionName not in NOT_COUNTED:
                leaderboards.count_changes(before)
            # a value the save game can't hold fails this call now, not the whole batch when the save is written
            encode = getattr(getattr(app.session_interface, "serializer", None), "encode", None)
            if encode is not None:
                encode(dict(session))
        if response is not None:
            return response
        print("No answer to", reqq.functionName)
    except Exception:
        app.logger.exception("Call %s failed, its changes are undone", reqq.functionName)
        if snapshot is not None:
            session.clear()
            session.update(pickle.loads(snapshot))
    return {"errorType": CALL_FAILED, "errorData": reqq.functionName, "userId": 1, "metadata": {"newPVE": 0},
            "data": None}


def call_response(reqq, batch_id):
    """The answer to one call of a batch, None if there is none."""
    resps = []

    if reqq.functionName == 'UserService.initUser':
        try:
            resps.append(user_response())
        except InvalidSaveException as error:
            print('Handling InvalidSaveException error:', error)
            # return make_response(redirect('/save-editor')) #can't do it here

    elif reqq.functionName == 'DataServicesService.getRequestFriends':
        resps.append(friend_response())
    elif reqq.functionName == 'PVPService.getUsersInvaderChallenges':
        resps.append(invader_response())
    elif reqq.functionName == 'ZlingshotService.presence':
        resps.append(zlingshot_response())
    elif reqq.functionName == 'DataServicesService.getRecentPlayers':
        resps.append(recent_response())
    elif reqq.functionName == 'DataServicesService.getFriendsInfo':
        resps.append(friend_info_response())
    elif reqq.functionName == 'UserService.tutorialProgress':
        resps.append(tutorial_response(reqq.params[0], reqq.sequence, batch_id))
    elif reqq.functionName == 'WorldService.performAction':
        wr = perform_world_response(reqq.params)
        resps.append(wr)
        report_world_log(reqq.params[0] + ' id ' + str(reqq.params[1].id) + '@' + reqq.params[1].position,
                         wr["data"], reqq.params, reqq.sequence, batch_id,
                         wr["metadata"].get('QuestComponent'), wr["metadata"].get('newPVE'))
    elif reqq.functionName == 'DataServicesService.getSuggestedNeighbors':
        resps.append(neighbor_suggestion_response())
    elif reqq.functionName == 'UserService.setSeenFlag':
        resps.append(seen_flag_response(reqq.params[0]))
    elif reqq.functionName == 'PVPService.createRandomFleetChallenge':
        resps.append(random_fleet_challenge_response(reqq.params[0]))
    elif reqq.functionName == 'WorldService.spawnFleet':
        resps.append(spawn_fleet(reqq.params[0]))
    elif reqq.functionName == 'PVPService.loadChallenge':
        resps.append(load_challenge_response(reqq.params[0]))
    elif reqq.functionName == 'WorldService.resolveBattle':
        try:
            resps.append(battle_complete_response(reqq.params[0]))
        except StaleBattleReference as error:
            print('Ignoring stale resolveBattle request:', error)
            resps.append(no_data_response())
    elif reqq.functionName == 'WorldService.genericString':
        resps.append(generic_string_response(reqq.params[0]))
    elif reqq.functionName == 'UserService.streakBonus':
        resps.append(streak_bonus_response(reqq.params[0]))
    elif reqq.functionName == 'UserService.setWorldName':
        resps.append(world_name_response(reqq.params[0]))
    elif reqq.functionName == 'WorldService.updateRoads':
        resps.append(update_roads_response(reqq.params[0], reqq.params[1] if len(reqq.params) > 1 else 0))
    elif reqq.functionName == 'UserService.streamPublish':
        resps.append(stream_publish_response(reqq.params))
    elif reqq.functionName == 'WorldService.stopMayhemEvent':
        resps.append(mayhem.stop_response(reqq.params[0], reqq.params[1]))
    elif reqq.functionName == 'UserService.saveOptions':
        resps.append(save_options_response(reqq.params[0]))
    elif reqq.functionName == 'WorldService.fullScreen':
        resps.append(full_screen_response())
    elif reqq.functionName == 'WorldService.viewZoom':
        resps.append(view_zoom_response(reqq.params[0].get('zoom')))
    elif reqq.functionName == 'WorldService.loadWorld':
        resps.append(load_world_response(reqq.params))
    elif reqq.functionName == 'VisitorService.help':
        resps.append(tend_ally_response(reqq.params))
    elif reqq.functionName == 'WorldService.beginNextCampaign':
        resps.append(next_campaign_response(reqq.params[0]))
    elif reqq.functionName == 'WorldService.addFleet':
        resps.append(add_fleet_response(reqq.params[0]))
    elif reqq.functionName == 'WorldService.assignConsumable':
        try:
            resps.append(assign_consumable_response(reqq.params[0]))
        except StaleBattleReference as error:
            print('Ignoring stale assignConsumable request:', error)
            resps.append(dummy_response())
    elif reqq.functionName == 'UserService.publishUserAction':
        resps.append(dummy_response())
    elif reqq.functionName == 'UserService.sendUserNotification':
        resps.append(dummy_response())
    elif reqq.functionName == 'WorldService.sendZaspReport':
        resps.append(dummy_response())
    elif reqq.functionName == 'ClansService.buyCrest':
        resps.append(dummy_response())
    elif reqq.functionName == 'ClansService.buyHealth':
        resps.append(dummy_response())
    elif reqq.functionName == 'ClansService.buySlots':
        resps.append(dummy_response())
    elif reqq.functionName == 'ClansService.clearNotifications':
        resps.append(dummy_response())
    elif reqq.functionName == 'ClansService.createClan':
        resps.append(dummy_response())
    elif reqq.functionName == 'ClansService.getClanInfo':
        resps.append(dummy_response())
    elif reqq.functionName == 'ClansService.getNeighborClanInfo':
        resps.append(dummy_response())
    elif reqq.functionName == 'ClansService.loadAllianceBattle':
        resps.append(dummy_response())
    elif reqq.functionName == 'ClansService.postGroupFeed':
        resps.append(dummy_response())
    elif reqq.functionName == 'ClansService.processMemberQueue':
        resps.append(dummy_response())
    elif reqq.functionName == 'ClansService.removeMember':
        resps.append(dummy_response())
    elif reqq.functionName == 'ClansService.addTaunt':
        resps.append(dummy_response())
    elif reqq.functionName == 'ClansService.updateName':
        resps.append(dummy_response())
    elif reqq.functionName == 'ClansService.updateCrest':
        resps.append(dummy_response())
    elif reqq.functionName == 'ClansService.updateTauntViewTime':
        resps.append(dummy_response())
    elif reqq.functionName == 'DeathMatchService.fetchOpponents':
        resps.append(dummy_response())
    elif reqq.functionName == 'DeathMatchService.joinRoom':
        resps.append(dummy_response())
    elif reqq.functionName == 'DeathMatchService.processRewardQueue':
        resps.append(dummy_response())
    elif reqq.functionName == 'ClansService.acceptQuest':
        resps.append(dummy_response())
    elif reqq.functionName == 'PVPService.acceptDecoBuildableRepel':
        resps.append(dummy_response())
    elif reqq.functionName == 'PVPService.acceptDefenseTowerRepel':
        resps.append(dummy_response())
    elif reqq.functionName == 'UserService.acceptedGDP':
        resps.append(dummy_response())
    elif reqq.functionName == 'UserService.acceptedTOS':
        resps.append(dummy_response())
    elif reqq.functionName == 'PVPService.acceptFriendRepel':
        resps.append(accept_friend_repel_response(reqq.params[0]))
    elif reqq.functionName == 'CrossPromoService.accepted':
        resps.append(dummy_response())
    elif reqq.functionName == 'UserService.acknowledgeTOSStatus':
        resps.append(dummy_response())
    elif reqq.functionName == 'UserService.reactivateFightMeter':
        resps.append(dummy_response())
    elif reqq.functionName == 'DominationModeService.addDominationChat':
        resps.append(dummy_response())
    elif reqq.functionName == 'UserService.addFriendPublish':
        resps.append(dummy_response())
    elif reqq.functionName == 'ClansService.completeQuest':
        resps.append(dummy_response())
    elif reqq.functionName == 'RequestService.partRequest':
        resps.append(part_request_response(reqq.params))
    elif reqq.functionName == 'WorldService.beginQuestBattle':
        resps.append(dummy_response())
    elif reqq.functionName == 'BlackMarketHelperService.tradeForPart':
        resps.append(black_market.trade_response(reqq.params))
    elif reqq.functionName == 'UserService.bookmarksDailySpin':
        resps.append(dummy_response())
    elif reqq.functionName == 'UserService.buyBack':
        resps.append(buy_back_response(reqq.params[0]))
    elif reqq.functionName == 'MiniGameService.buyMiniGameFuel':
        resps.append(dummy_response())
    elif reqq.functionName == 'PVPService.buyCrewRepelPosition':
        resps.append(buy_crew_repel_position_response(reqq.params[0]))
    elif reqq.functionName == 'UserService.buyExpansion':
        resps.append(buy_expansion_response(reqq.params[0]))
    elif reqq.functionName == 'UserService.buyFullHeal':
        resps.append(buy_full_heal_response(reqq.params[0]))
    elif reqq.functionName == 'UserService.buyItem':
        resps.append(buy_item_response(reqq.params[0]))
    elif reqq.functionName == 'UserService.buyItems':
        resps.append(buy_items_response(reqq.params[0]))
    elif reqq.functionName == 'UserService.useItem':
        resps.append(use_item_response(reqq.params[0]))
    elif reqq.functionName == 'UserService.buyMOTDItem':
        resps.append(dummy_response())
    elif reqq.functionName == 'UserService.buyQuestRestartTask':
        resps.append(buy_quest_restart_task_response(reqq.params[0]))
    elif reqq.functionName == 'UserService.buyQuestTask':
        resps.append(buy_quest_task_response(reqq.params[0]))
    elif reqq.functionName == 'UserService.buyRewardItem':
        resps.append(buy_reward_item_response(reqq.params[0]))
    elif reqq.functionName == 'WorldService.calculateRansom':
        resps.append(dummy_response())
    elif reqq.functionName == 'PVPService.cancelUnstartedChallenge':
        resps.append(cancel_unstarted_challenge_response())
    elif reqq.functionName == 'UserService.checkForPromoReward':
        resps.append(dummy_response())
    elif reqq.functionName == 'UserService.clearOldFlashTokens':
        resps.append(dummy_response())
    elif reqq.functionName == 'UserService.clearIncentive':
        resps.append(dummy_response())
    elif reqq.functionName == 'UserService.collectLeaderboards':
        resps.append(leaderboards.collect_response(reqq.params[0]))
    elif reqq.functionName == 'PVPService.completeSocialRepel':
        resps.append(occupation.complete_social_repel(reqq.params[0]))
    elif reqq.functionName == 'UserService.crewNeighborPoll':
        resps.append(dummy_response())
    elif reqq.functionName == 'UserService.crewZMCEvent':
        resps.append(dummy_response())
    elif reqq.functionName == 'MiniGameService.dropBomb':
        resps.append(dummy_response())
    elif reqq.functionName == 'UserService.energizerSetup':
        resps.append(dummy_response())
    elif reqq.functionName == 'UserService.EPGiftSend':
        resps.append(dummy_response())
    elif reqq.functionName == 'UserService.finishSpy':
        resps.append(dummy_response())
    elif reqq.functionName == 'PVPService.setEspionageHQData':
        resps.append(dummy_response())
    elif reqq.functionName == 'WorldService.exitBattle':
        resps.append(exit_battle_response())
    elif reqq.functionName == 'WorldService.expireAQuest':
        resps.append(expire_quest_response(reqq.params[0]))
    elif reqq.functionName == 'PVPService.getFightList':
        resps.append(fight_list_response())
    elif reqq.functionName == 'UserService.flashFeedRedeemItem':
        resps.append(dummy_response())
    elif reqq.functionName == 'UserService.EPGiftThankYou':
        resps.append(dummy_response())
    elif reqq.functionName == 'PVPService.getAllChallenges':
        resps.append(dummy_response())
    elif reqq.functionName == 'DominationModeService.getDominationChat':
        resps.append(dummy_response())
    elif reqq.functionName == 'DominationModeService.getDominationModeOpponentList':
        resps.append(dummy_response())
    elif reqq.functionName == 'UserService.getFBCreditPromoStatus':
        resps.append(dummy_response())
    elif reqq.functionName == 'FeedService.getFeed':
        resps.append(dummy_response())
    elif reqq.functionName == 'UserService.getLeaderboards':
        resps.append(leaderboards.get_response(reqq.params[0], get_saves()))
    elif reqq.functionName == 'PVPService.getNeighborVisitChallenges':
        resps.append(neighbor_invader_response(reqq.params[0]))
    elif reqq.functionName == 'UserService.getPrisonerInfo':
        resps.append(dummy_response())
    elif reqq.functionName == 'DataServicesService.getPromoData':
        resps.append(dummy_response())
    elif reqq.functionName == 'UserService.getTargetingData':
        resps.append(dummy_response())
    elif reqq.functionName == 'UserService.getTargetingGroups':
        resps.append(dummy_response())
    elif reqq.functionName == 'UserService.grantWatchToEarnRewardNew':
        resps.append(dummy_response())
    elif reqq.functionName == 'DominationModeService.loadDominationModeBattle':
        resps.append(dummy_response())
    elif reqq.functionName == 'PVPService.loadEnemyFleetForChallenge':
        resps.append(random_enemy_fleet_challenge_response(reqq.params[0]))
    elif reqq.functionName == 'QuestSurvivalModeService.loadQuestSurvivalMode':
        resps.append(dummy_response())
    elif reqq.functionName == 'SurvivalModeService.loadSurvivalMode':
        resps.append(load_survival_mode_response(reqq.params[0]))
    elif reqq.functionName == 'UserService.lcs':
        resps.append(dummy_response())
    elif reqq.functionName == 'DataServicesService.getMatchmakingUsersData':
        resps.append(dummy_response())
    elif reqq.functionName == 'UserService.matchMakingOptFlag':
        resps.append(dummy_response())
    elif reqq.functionName == 'WorldService.mechlabStatus':
        resps.append(titan_lab.status_response(reqq.params[0]))
    elif reqq.functionName == 'UserService.megaSeriesReset':
        resps.append(megaseries.reset_response(reqq.params))
    elif reqq.functionName == 'ZlingshotService.fetch':
        resps.append(dummy_response())
    elif reqq.functionName == 'MFSService.collectReward':
        resps.append(dummy_response())
    elif reqq.functionName == 'UserService.motdAction':
        resps.append(dummy_response())
    elif reqq.functionName == 'WorldService.multiHarvest':
        resps.append(multi_harvest_response(reqq.params))
    elif reqq.functionName == 'DataServicesService.getRecommendedNeighbors':
        resps.append(dummy_response())
    elif reqq.functionName == 'WorldService.openDialog':
        resps.append(dummy_response())
    elif reqq.functionName == 'UserService.promoAction':
        resps.append(dummy_response())
    elif reqq.functionName == 'UserService.purchaseAmmoRefill':
        resps.append(dummy_response())
    elif reqq.functionName == 'UserService.purchaseContractUnlock':
        resps.append(purchase_contact_unlock(reqq.params[0]))
    elif reqq.functionName == 'UserService.purchaseEnergyRefill':
        resps.append(purchase_energy_refill_response(reqq.params[0]))
    elif reqq.functionName == 'UserService.purchaseManaRefill':
        resps.append(purchase_mana_refill_response())
    elif reqq.functionName == 'UserService.purchaseUnlock':
        resps.append(purchase_unlock_response(reqq.params[0]))
    elif reqq.functionName == 'PVPService.globalPVPOptInOut':
        resps.append(slot_machine.opt_in_response(reqq.params[0]))
    elif reqq.functionName == 'PVPService.slotMachineSpin':
        resps.append(slot_machine.spin_response(reqq.params[0]))
    elif reqq.functionName == 'PVPService.slotMachineSpinBuy':
        resps.append(dummy_response())
    elif reqq.functionName == 'PVPService.immunityExtend':
        resps.append(pvp_immunity.extend_response())
    elif reqq.functionName == 'PVPService.immunityStart':
        resps.append(pvp_immunity.start_response())
    elif reqq.functionName == 'PVPService.occupationPlace':
        resps.append(occupation_place_response(reqq.params))
    elif reqq.functionName == 'PVPService.pillage':
        resps.append(pillage_response(reqq.params))
    elif reqq.functionName == 'UserService.doFavQuest':
        resps.append(dummy_response())
    elif reqq.functionName == 'UserService.doSeenQuestNotification':
        resps.append(dummy_response())
    elif reqq.functionName == 'UserService.questTreeReset':
        resps.append(quest_trees.reset_response(reqq.params))
    elif reqq.functionName == 'UserService.questTreeSetMode':
        resps.append(quest_trees.set_mode_response(reqq.params))
    elif reqq.functionName == 'UserService.questTreeStartQuest':
        resps.append(quest_trees.start_quest_response(reqq.params))
    elif reqq.functionName == 'UserService.questTreeUnlockQuest':
        resps.append(quest_trees.unlock_quest_response(reqq.params))
    elif reqq.functionName == 'PVPService.rejectDecoBuildableRepel':
        resps.append(dummy_response())
    elif reqq.functionName == 'PVPService.rejectDefenseTowerRepel':
        resps.append(dummy_response())
    elif reqq.functionName == 'PVPService.rejectFriendRepel':
        resps.append(reject_friend_repel_response(reqq.params[0]))
    elif reqq.functionName == 'UserService.removeExpiredInventory':
        resps.append(remove_expired_inventory_response(reqq.params[0]))
    elif reqq.functionName == 'WorldService.removeExtraInventoryBuildings':
        resps.append(dummy_response())
    elif reqq.functionName == 'WorldService.removeExtraWorldBuildings':
        resps.append(dummy_response())
    elif reqq.functionName == 'UserService.setTitanName':
        resps.append(titan_lab.name_response(reqq.params[0]))
    elif reqq.functionName == 'RequestService.allianceInviteRequest':
        resps.append(dummy_response())
    elif reqq.functionName == 'RequestService.allianceJoinRequest':
        resps.append(dummy_response())
    elif reqq.functionName == 'RequestService.crewRequest':
        resps.append(crew_request_response(reqq.params))
    elif reqq.functionName == 'RequestService.invasionHelpRequest':
        resps.append(dummy_response())
    elif reqq.functionName == 'RequestService.neighborRequest':
        resps.append(dummy_response())
    elif reqq.functionName == 'RequestService.giftRequest':
        resps.append(dummy_response())
    elif reqq.functionName == 'WorldService.resetParliamentDestroyed':
        resps.append(mayhem.reset_destroyed_response())
    elif reqq.functionName == 'PVPService.retrieveNeighborRepelChallenge':
        resps.append(neighbor_repel_challenge_response(reqq.params))
    elif reqq.functionName == 'PVPService.reviveAllies':
        resps.append(revive_allies.revive_response(reqq.params))
    elif reqq.functionName == 'WorldService.reviveUnits':
        resps.append(revive_units_response(reqq.params[0]))
    elif reqq.functionName == 'WorldService.moveRoad':
        resps.append(update_roads_response(reqq.params[0]))
    elif reqq.functionName == 'WorldService.sellRoad':
        resps.append(update_roads_response(reqq.params[0]))
    elif reqq.functionName == 'PVPService.seenPrisonCampNotification':
        resps.append(dummy_response())
    elif reqq.functionName == 'PVPService.seenStrikeTeamComment':
        resps.append(dummy_response())
    elif reqq.functionName == 'WorldService.select':
        resps.append(select_response(reqq.params[0]))
    elif reqq.functionName == 'UserService.setCommandoAnimationDone':
        resps.append(dummy_response())
    elif reqq.functionName == 'UserService.setCurrentCampaign':
        resps.append(dummy_response())
    elif reqq.functionName == 'PVPService.setDefenderComment':
        resps.append(dummy_response())
    elif reqq.functionName == 'UserService.setEnergiserAnimationDone':
        resps.append(dummy_response())
    elif reqq.functionName == 'UserService.setFBCreditParticipation':
        resps.append(dummy_response())
    elif reqq.functionName == 'PVPService.setInvasionComment':
        resps.append(dummy_response())
    elif reqq.functionName == 'PVPService.setStrikeTeamComment':
        resps.append(dummy_response())
    elif reqq.functionName == 'UserService.setTag':
        resps.append(dummy_response())
    elif reqq.functionName == 'UserService.spend':
        resps.append(spend_response(reqq.params[0]))
    elif reqq.functionName == 'DeathMatchService.loadBattle':
        resps.append(dummy_response())
    elif reqq.functionName == 'WorldService.startMayhemEvent':
        resps.append(mayhem.start_response(reqq.params[0], reqq.params[1]))
    elif reqq.functionName == 'MiniGameService.loadGame':
        resps.append(dummy_response())
    elif reqq.functionName == 'MiniGameService.stop':
        resps.append(dummy_response())
    elif reqq.functionName == 'UserService.streamPublishWithComment':
        resps.append(dummy_response())
    elif reqq.functionName == 'UserService.superOreOrder':
        resps.append(dummy_response())
    elif reqq.functionName == 'UserService.setSurvivalModeToaster':
        resps.append(dummy_response())
    elif reqq.functionName == 'UserService.treasureVaultSpin':
        resps.append(treasure_vault.spin_response(reqq.params[0], reqq.params[1]))
    elif reqq.functionName == 'UserService.unitDropRevealAll':
        resps.append(dummy_response())
    elif reqq.functionName == 'UserService.unitDropSwitchUnit':
        resps.append(dummy_response())
    elif reqq.functionName == 'UserService.unitUnlock':
        resps.append(unit_unlock_response(reqq.params[0]))
    elif reqq.functionName == 'UserService.buyUnlimitedEnergy':
        resps.append(dummy_response())
    elif reqq.functionName == 'UserService.unlockResource':
        resps.append(unlock_resource_response(reqq.params[0], reqq.params[1]))
    elif reqq.functionName == 'DominationModeService.updateDefenseForce':
        resps.append(dummy_response())
    elif reqq.functionName == 'WorldService.upgradeResearchBuilding':
        resps.append(upgrade_research_building_response(reqq.params[0]))
    elif reqq.functionName == 'UserService.upgradeState':
        resps.append(upgrade_state_response(reqq.params))
    elif reqq.functionName == 'UserService.useItem':
        resps.append(dummy_response())
    elif reqq.functionName == 'PVPService.useStrikeTeam':
        resps.append(dummy_response())
    elif reqq.functionName == 'UserService.viralSurfacingSeen':
        resps.append(dummy_response())
    elif reqq.functionName == 'VisitorService.accept':
        resps.append(accept_tend_ally_response(reqq.params))
    elif reqq.functionName == 'VisitorService.decline':
        resps.append(decline_tend_ally_response(reqq.params))
    elif reqq.functionName == 'VisitorService.helpedInvalid':
        resps.append(dummy_response())
    elif reqq.functionName == 'UserService.grantWatchToEarnReward':
        resps.append(dummy_response())
    elif reqq.functionName == 'ZlingshotService.zoom':
        resps.append(dummy_response())
    else:
        resps.append(dummy_response())

    if reqq.functionName != 'UserService.tutorialProgress' and reqq.functionName != 'WorldService.performAction':
        report_other_log(reqq.functionName, resps[-1] if resps else None, reqq, batch_id)
    return resps[-1] if resps else None


def init_user():
    # global game_objects
    unit = "U01,,,,"

    # resources = {"energy": 100, "coins": 100000, "oil": 7000, "wood": 5000, "aluminum": 9000,
    #                                 "copper": 4000, "gold": 3000, "iron": 2000, "uranium": 1000}

    resources = {"energy": 25, "coins": 5000, "oil": 25, "wood": 150, "aluminum": 1000,
                 "copper": 0, "gold": 0, "iron": 0, "uranium": 0}

    # xp = 20000
    # level =100
    # zcash = 1000
    # energy = 200
    # energy_max = 400
    xp = 0
    level = 1
    zcash = 15
    energy = 25
    energy_max = 25

    # user_fleet = {
    #     "type": "army",
    #     "uid": "0",
    #     "name": "FleetName",
    #     "status": 0,
    #     "target": "",
    #     "consumables": [],
    #     "inventory": [],
    #     "playerLevel": 1,
    #     "specialBits": None,
    #     "lost": None,
    #     "lastUnitLost": None,
    #     "lastIndexLost": None,
    #     "allies": None,
    #     "battleTarget": None,
    #     "battleTimestamp": None,
    #     "ransomRandom": None,
    #     "ransomResource": None,
    #     "ransomAmount": None,
    #     "units": [unit],  # only one unit for tutorial [unit, unit, unit],
    #     "store": [0],  # [0, 0, 0],
    #     "fleets": None,
    #     "upgrades": None,
    #     "hp": None
    # }

    user = {
        "userInfo": {
            "player": {
                "uid": get_zid(),
                "lastTrackingTimestamp": 0,
                "viralSurfacing": {"seen": [], "counts": {}},
                "crewNeighbors": [],
                "dm_band": None,
                "dm_endTS": None,
                "tutorialProgress": "",
                "xp_multiplier": 1,
                "cp_static": 1,
                "lightningDeals": {},
                "friendFlashSessionInfo": {},
                "m_friendFlashEPBank": 1000,
                "playerResourceType": 3,  # 0:coins 1:oil 2: wood 3:alum,
                "meetsCriteriaLowWalletOnly": False,
                "newInstallExperiments": None,
                "staticWorkers": 20,
                "staticWorkersCap": 100,
                # "expansions": {
                #     "data": [4294967295, 4294967295, 4294967295, 4294967295, 4294967295, 4294967295, 4294967295,
                #              4294967295, 4294967295, 4294967295, 4294967295, 4294967295, 4294967295, 4294967295,
                #              4294967295, 4294967295, 4294967295, 4294967295, 4294967295, 4294967295, 4294967295,
                #              4294967295, 4294967295]},
                "expansions": {"data": [0,0,0,0,805306368,6291456,49152,0,0,0,0]},
                "questTrees": {},
                "questTreeUnlocks": {},
                "questTreeData": {},
                "starredQuests": [],
                "seenQuests": [],
                "megaseriesList": {},
                "questGatesComplete": False,
                "warpSeconds": 0,
                "worldGamesOver": 0,
                "lastLoginTimestamp": 0,
                "RUXStatus": False,
                "RUXQuest": False,
                "RUXDay": 0,
                "RUXInitShow": False,
                "RUXDelta": 0,
                "MFSRewardPoints": 0,
                "MFSRewardClaimed": False,
                "MFSRewardLap": 0,
                "mana": {"value": 100},
                "cash": zcash,
                "level": level,
                "xp": xp,
                "numCashTransactions": 100,
                "cashPurchasedTotal": 1000,
                "transactionLog": [],
                "combatSpecialBits": None,
                "promos": None,
                "autopromo": None,
                "motdMerchHistory": None,
                "motdMerchUnlockHistory": None,
                "lufCodes": None,
                "lufEndDate": 0,
                "lufZRTData": None,
                "lufCodesLevelUnlocked": None,
                "miniGamePlayedTS": 0,
                "bomberFuel": 1000,
                "bombTierReached": 0,
                "miniGameRewardTier": 0,
                "miniGameRewards": [],
                "miniGameTotalFuel": 1500,
                "mgrsData": "",
                "seenFlags": {},
                # seen "introCine":True otherwise blackscreen but no startepisode then ->  either false (ZGlobal.noIntroCineVariant != ZGlobal.EXPERIMENT_NO_INTRO_CINE && Zlab.getFlashVar("mute") == null)
                "motdsViewed": [],
                "motdsAccepted": [],
                "mayhemEvents": {},  # MayhemManager.init reads player.mayhemEvents
                "bountyCenter": {"lastActivated": 0, "bountyBonds": 0},
                "energizerRefill": 1000,
                "energiserEventFinished": False,
                "energiserAnimationInitTime": 0,
                "energyDeduct": 0,
                "energizerMax": 1000,
                "energy": energy,
                "energyMax": energy_max,
                "unlimitedEnergyTS": 0,
                "unlimitedEnergyIndex": 0,
                "lastEnergyCheck": datetime.now().timestamp(),
                "ammo": 1234,
                "ammoMax": 2000,
                "options": {"musicDisabled": False, "sfxDisabled": False},
                "socialLevelGood": 100,
                "socialXpGood": 10000,
                "socialLevelBad": 0,
                "socialXpBad": 0,
                "scrap": None,
                "enableIdlePopup": False,
                "enableInterPage": False,
                "enableOnetimePopup": False,
                "alliesUsed": None,
                "storageData": {},
                "inventory": {"items": {"B01": 20}},
                "neighborVisits": {},
                "unlockedUnits": [],
                "unlockedItems": [],
                "unlockedContracts": [],
                "tags": {},
                "consumableUsedByCode": None,
                "treasureVaultOpenTS": 0,
                "watchToEarn": {"dailyWatchCount": 0, "dailyWatchStartTime": 0},
                "userGroups": None,
                "flashFeedTokens": None,
                "lastSurvialModeToaster": 0,
                "clanStatus": None,
                "allianceStorage": None,
                "acceptedAllianceQuests": None,
                "isCIP": False,
                "acceptedGDP": True,
                "acceptedTOS": True,
                "fightMeter": {"lastActivated": 0, "lastInitWeek": 0, "weekInitTarget": 0},
                "fightsPerDay": 1,
                # "fleets": None,
                "activeVirals": {},
                "sequentialLogins": 1,
                "mechDailyRewardOffset": 0,

                "world": {
                    "deathMatch": None
                }
            },
            "worldName": "Rising Empire",
            "titanName": "Titan",
            "isCIP": False,
            "dominanceDefaultFleets": [],
            "bookmarkReward": 0,
            "iconCodes": None,

            "world": {"fleets": [], "enemies": [], "globalFleetId": 0, "battleStatus": {},  # user_fleet
                      "research": {}, "research2": {"buildingTypesUpgraded": None, "treesUnlocked": None},
                      "resourceOrder": ["aluminum", "copper", "gold", "iron", "uranium"],
                      "globalObjectId": 10000,  # initial id high enough not to overlap with preloaded objects
                      "sizeX": 200,
                      "sizeY": 200,
                      "ownerId": 0,
                      "randSeedW": rand_seed_w,
                      "randSeedZ": rand_seed_z,
                      "unitDropData": {"unclaimedUnits": []},
                      "islands": 1,
                      "roadData": initial_island["roads"],
                      "objects": initial_island["objects"],
                      "rewardRandSeedW": 484584,
                      "rewardRandSeedZ": 7549,
                      "ransomRandSeedW": 456647,
                      "ransomRandSeedZ": 4546,
                      "scrapRandSeedW": 5646,
                      "scrapRandSeedZ": 3567,
                      "resources": resources,
                      "campaign": {"current": "camp001", "active": {}, "mastery": {}}
                      }

        },
        "neighbors": get_allies_info(get_saves()),
        "unlockedResource": {"aluminum": 3, "copper": 4, "gold": 5, "iron": 6},
        "showBookmark": True,
        "firstDay": True,
        "survivalMode": None,
        "prisonerInfo": [],
        "pvp": {"invaders": {"pve": {"quest": True}}, "gpInv": None, "nAssists": None, "immunity": [],
                "notifications": None, "pcCapturedNotify": None, "pcEscapedNotify": None},
        "autoFilledCrewBuildings": None,
        "numCrewNeighborsDirty": 0,
        "ineligibleGiftRecipients": [],
        "priceTestSettings": {},
        "buyBackSettings": {},
        "DEATHMATCH_FRAG_LIMITS": None,
        "DEATHMATCH_CACHE_TTL": None,
        "DEATHMATCH_OPP_COOLDOWN": None,
        "DEATHMATCH_STANDARD_REWARDS": None,
        "DEATHMATCH_GRAND_REWARDS": None,
        "DEATHMATCH_START_TIME": None,
        "DEATHMATCH_DURATION": None,
        "clansInfo": None,
        "immunityTimeVariant": 0,
        "experiments": {"empire_combataicancritical": 2, "empire_decorations_master": 2, "empire_doober_pickup": 3,
                        "empires_consumable_2": 3, "empire_research_shield_upgrade": 2, "empires_support_units": 5,
                        "empire_buildable_zrig_master": 3, "empire_request2_master": 2, "empire_mfs_uili": 4,
                        "empire_survivalmode3_master": 3, "empire_survivalMode_master": 2,
                        "empire_survivalmode_enhancements": 2, "empire_mech_fight_master": 3, "empire_mech_fight_gate_flat": 5,
                        "empire_mech_lab_master": 3, "empire_titanresearch_master": 2, "empire_tier_8": 4,
                        "empire_campv2_enabled": 2, "empire_campaign_mastery": 2},
        "completedQuests": [],
        "decorationsInfo": None,
        "treasureVaultHighlights": None,
        "crewSlotCostExperiment": 0,
        "combatAllyGatingVarient": 0,
        "cashOnLevelUpVarient": 0,
        "immunityViralVarient": 0,
        "autopublishFeedVarient": 0,
        "autopublishFeedMessageVarient": 0,
        "publishFeedPermissionVarient": 0,
        "autopublishAllFeedVarient": 0,
        "researchPartsVariantArmy": 0,
        "researchPartsVariantNavy": 0,
        "researchPartsVariantAir": 0,
        "noIntroCineVariant": 2,  # disable intro cinematics (we don't have yet)
        "energyRewardVariant_v2": 0,
        "energyRewardVariant_v3": 0,
        "allyTimeoutVariant": 0,
        "speedUpViralVarient": 0,
        "pricetestEarlyUnitUnlockVariant": 0,
        "starterBundleVariant": 0,
        "meetsCriteriaStarterPack": False,
        "energyRewardModVariant": 0,
        "enhancedProgressBarVariant": 0,
        "epSpendConfirmation": 0,
        "leaderboardsVariant": 0,
        "survivalModeMaster": 0,
        "survivalModeContinueCost": 0,
        "survivalModeCardAccess": 0,
        "INTERSTITIAL_GIFTING_REWARDS": "",
        "FREE_GIFT_PARTS_BUILDING_DATA": "",
        "snid": 0,
        "snuid": 0,
        "visitorHelpRequests": {},
        "LE_DISCOUNT_SALE": 0,
        "LOW_EP_POPUP": None,
        "COMBAT_NO_ENERGY": 0,
        "COMBAT_DOUBLE_XP": 2,
        "COMBAT_HALF_RANSOM": 1,
        "overlaySurveyURL": None,
        "friendBarVarient": 0,
        "requestTracker": {"giftRequestSent": {}, "helpRequestSent": {}, "crewRequestSent": {},
                           "neighborRequestSent": {}, "repelInvasionRequestSent": {}, "allianceInviteRequestSent": {}},
        "activeRequests": {"request_speedup": None, "request_buildingpart_send": None, "request_crew": None,
                           "request_gift_request": None, "request_gift_send": None, "request_neighbor": None,
                           "request_repel_invasion": None, "request_alliance_invite": None},
        "activeGiftRequests": [],
        "activeHelpRequests": [],
        "allPendingNeighbors": [],
        "playerAsn": 1,
        "questInitAsn": 1,
        "partsGatherInitAsn": 1,
        "blackmarketItems": None,
        "worldEvents": None,
        "FLASHFEED_EXPIRE_TIME": 0,
        "FB_REQ_PERMS": "gdpr",
    }
    return user


# Q0516 ? start
def user_response():
    new_quests = []
    saves = get_saves()
    if 'user_object' in session:
        print("Loading user from save")
        if not validate_save(session):
            print("invalid save file")
            raise InvalidSaveException
        if move_nested_backups(session):
            session.modified = True
            print("Moved save game backups to the backup database")
        # the save game as it was loaded: the migration backup holds this, not what the lines below have changed
        needs_migration = session.get('save_version') != version or is_0_08a_preview(session.get('save_version'))
        original = backup_snapshot() if needs_migration else None
        user = session['user_object']
        user["userInfo"]["player"]["uid"] = get_zid()
        if session.get('save_version') != version:
            print("WARNING: Save game was saved with version", session.get('save_version'), "while game is version",
                  version)

        qc = session['quests']

        user["neighbors"] = get_allies_info(saves)

        meta = {"newPVE": 0, "QuestComponent": [e for e in session['quests'] if e["complete"] == False]}

    else:
        original = None
        user = copy.deepcopy(init_user())
        print("initialized new")
        session['user_object'] = user
        # qc = [{"name": "Q0516", "complete":False, "expired":False,"progress":[0],"completedTasks":0}]
        session['quests'] = []

        session['save_version'] = version
        session['original_save_version'] = version
        session['saved_on'] = datetime.now().timestamp()
        meta = {"newPVE": 0, "QuestComponent": [e for e in session['quests'] if e["complete"] == False]}
        new_quest_with_sequels("Q0516", new_quests, meta)

    # session['user_object']["userInfo"]["player"]["tutorialProgress"] = "tut_step_krunsch1Battle2Speeech" #'tut_step_inviteFriendsViral'
    # session['user_object']["userInfo"]["player"]["tutorialProgress"] = 'tut_step_remindCombatUIWaitForPreBattleUI'
    # session['user_object']["userInfo"]["player"]["tutorialProgress"] = 'tut_step_remindCombatUIClearCircles'
    # session['user_object']["userInfo"]["player"]["lastEnergyCheck"] = datetime.now().timestamp()
    # save migration only
    # if "lastEnergyCheck" not in session['user_object']["userInfo"]["player"]:
    #     session['user_object']["userInfo"]["player"]["lastEnergyCheck"] = datetime.now().timestamp()

    replenish_energy()

    session["battle"] = None
    session["fleets"] = {}
    session['population'] = lookup_yield()

    if "market" not in session:
        session["market"] = {}
    # #temp migration
    # session['user_object']["experiments"]["empire_store_sorting_rev_enhanced"] = 0
    # session['user_object']["experiments"]["empires_shop_improvements"] = 0
    session['user_object']["experiments"]["empire_combataicancritical"] = 2
    unlock_expansion(156)
    unlock_expansion(157)
    unlock_expansion(181)
    unlock_expansion(182)
    unlock_expansion(206)
    unlock_expansion(207)
    # battle_status = 0
    # island = 2
    # replay_island = 0
    #
    # status_campaign = battle_status | replay_island << 8 | island << 20
    # status_campaign_2 = battle_status | replay_island << 8 | 5 << 20
    # # #
    # user['userInfo']['world']['campaign'] = {"current": "camp001", "active":{'C000': {"status": status_campaign, "fleets":[]},
    #                                                                        'C003': {"status": status_campaign_2, "fleets":[]}}, "mastery": {}}

    # user['userInfo']['world']['campaign'] =  {"current": "camp001", "active": {}, "mastery": {}}
    # user['userInfo']['world']['campaign'] =  {"current": "camp001", "active": {'C000': {"status": 1 << 20, "fleets":[]}}, "mastery": {}}

    # session['campaign'] = {}
    # session['campaign']['C003'] = {'island':4} #will receive a next "island": 1

    # if ""B01": 20"


    item_inventory = session['user_object']["userInfo"]["player"]["inventory"]["items"]
    if item_inventory.get("B01", 0) < 20:
        item_inventory["B01"] = 20
        print("Refilling upgrade blueprints to 20")  # until friend gift mechanisms are working
    if item_inventory.get("B05", 0) < 25:
        item_inventory["B05"] = 25
        print("Refilling advanced hull plating to 25")  # until friend gift mechanisms are working
    if item_inventory.get("B18", 0) < 25:
        item_inventory["B18"] = 25
        print("Refilling propeller to 25")  # until friend gift mechanisms are working
    if item_inventory.get("B04", 0) < 25:
        item_inventory["B04"] = 25
        print("Refilling mission map to 25")  # until friend gift mechanisms are working
    if item_inventory.get("B23", 0) < 25:
        item_inventory["B23"] = 25
        print("Refilling blast shield to 25")  # until friend gift mechanisms are working
    if item_inventory.get("B17", 0) < 25:
        item_inventory["B17"] = 25
        print("Refilling deck turret to 25")  # until friend gift mechanisms are working

    mechLab_inventory_req = session['user_object']["userInfo"]["player"]["xp"]
    # Set level 21 (1881 xp) for all players to get Titan Lab in inventory
    if mechLab_inventory_req > 1880:
        # every session should only get once
        if not any(i["itemName"] == "MechLab" for i in session['user_object']["userInfo"]["world"]["objects"]):
            if item_inventory.get("TL01", 0) < 1:
                item_inventory["TL01"] = 1
                print("Level 21 has been reached, Titan Lab unlocked at inventory")

    event_buildings.update_event_buildings(user, new_quests, meta)
    treasure_vault.update_treasure_vault(user, new_quests, meta)
    slot_machine.update_slot_machine(user)
    bounty_center.update_bounty_center(user, new_quests, meta)
    mayhem.update_mayhem(user)
    world_games.update_world_games(user, new_quests, meta)
    le_factory.update_le_factory(user)
    defense_tower.update_defense_tower(user, new_quests, meta)
    neighborhood.update_neighborhood(user, new_quests, meta)
    warehouses.update_warehouses(user, new_quests, meta)
    leaderboards.update_leaderboards(user)
    bot_raids.update_raids(user)
    handle_quest_progress(meta, progress_inventory_count())
    handle_quest_progress(meta, progress_neighbor_count())
    handle_quest_progress(meta, progress_upgrades_count())

    activate_unlocked_quests(new_quests, meta)
    quest_trees.update_quest_trees(user, new_quests, meta)
    megaseries.update_megaseries(user, new_quests, meta)

    for neighbor in user["neighbors"]:
        if neighbor["uid"] in [MIN_ADMIN_ID, MAX_ADMIN_ID]:
            neighbor["level"] =  user["userInfo"]["player"]["level"] + 5

    if session.get('save_version') != version or is_0_08a_preview(session.get('save_version')):
        print("Trying migration")
        migrate(meta, session.get('save_version'), version, original)

    sleep(0.05)  # bugfix required delay for loading entire screen

    # for e in session['user_object']["userInfo"]["world"]["objects"]:
    #     e['lastUpdated'] = 1308211628  #1 minute earlier to test
    user["completedQuests"] = [e["name"] for e in session['quests'] if e["complete"] == True]

    merge_quest_progress(new_quests, meta['QuestComponent'], "output quest")
    merge_quest_progress(new_quests, session['quests'], "session quest")
    user_response = {"errorType": 0, "userId": get_zid(), "metadata": meta,
                     # {"name": "Q0531", "complete":False, "expired":False,"progress":[0],"completedTasks":0},{"name": "QW120", "complete":False, "expired":False,"progress":[0],"completedTasks":0}
                     # not kept in the save game: the client asks for it again when it opens the leaderboards
                     "data": {**user, "leaderboards": leaderboards.results(saves)} if settings.leaderboards else user}
    return user_response


def friend_response():
    friend_types = ["recommendedFriends", "zyngaFriends", "empireFriends", "sevenDayFriends", "fourteenDayFriends",
                    "thirtyDayFriends", "payerFriends", "allFriends", "zyngaFriendsByEngagement", "empireFriendsByEngagement"]
    friend = {friend_type: {"data": [ally["friend"] for ally in allies.values() if ally.get("friend") and ally.get(friend_type)]} for friend_type in friend_types}



    #     "recommendedFriends": {"data": [{"zid": 124, "uid":124, "first_name": "MissTery", "sex": 'F',"portrait": "assets/game/GeneralAssetGroup_UI.swf/TheVille_50.png",
    # "pic": "assets/game/GeneralAssetGroup_UI.swf/TheVille_50.png",
    # "pic_square": "assets/game/GeneralAssetGroup_UI.swf/TheVille_50.png"}]},
    #     "zyngaFriends": {"data": [{"zid": 124,"uid":124, "first_name": "MissTery", "sex": 'F', "portrait": "assets/game/GeneralAssetGroup_UI.swf/TheVille_50.png",
    # "pic": "assets/game/GeneralAssetGroup_UI.swf/TheVille_50.png",
    # "pic_square": "assets/game/GeneralAssetGroup_UI.swf/TheVille_50.png"}]},
    #     "empireFriends": {"data": [{"zid": 124,"uid":124, "first_name": "MissTery", "sex": 'F', "portrait": "assets/game/GeneralAssetGroup_UI.swf/TheVille_50.png",
    # "pic": "assets/game/GeneralAssetGroup_UI.swf/TheVille_50.png",
    # "pic_square": "assets/game/GeneralAssetGroup_UI.swf/TheVille_50.png"}]},
    #     "sevenDayFriends": {"data": [{"zid": 124, "uid":124,"first_name": "MissTery", "sex": 'F', "portrait": "assets/game/GeneralAssetGroup_UI.swf/TheVille_50.png",
    # "pic": "assets/game/GeneralAssetGroup_UI.swf/TheVille_50.png",
    # "pic_square": "assets/game/GeneralAssetGroup_UI.swf/TheVille_50.png"}]},
    #     "fourteenDayFriends": {"data": []},
    #     "thirtyDayFriends": {"data": []},
    #     "payerFriends": {"data": []},
    #     "allFriends": {"data": [{"zid": 124,"uid":124, "first_name": "MissTery", "sex": 'F',"portrait": "assets/game/GeneralAssetGroup_UI.swf/TheVille_50.png",
    # "pic": "assets/game/GeneralAssetGroup_UI.swf/TheVille_50.png",
    # "pic_square": "assets/game/GeneralAssetGroup_UI.swf/TheVille_50.png"}]},
    #     "zyngaFriendsByEngagement": {"data": []},
    #     "empireFriendsByEngagement": {"data": []},


    friend_response = {"errorType": 0, "userId": 1, "metadata": {"newPVE": 0},
                       "data": friend}
    return friend_response


def invader_response():
    invader_response = {"errorType": 0, "userId": 1, "metadata": {"newPVE": 0},
                        "data": [invader_entry(k[1:]) for k, v in session['user_object']["pvp"]["invaders"].items() if k != "pve"]}
    return invader_response


def fight_list_response():
    return {"errorType": 0, "userId": 1, "metadata": {"newPVE": 0}, "data": bot_empires.fight_list()}


def neighbor_invader_response(uid):
    saves = [save for save in [bot_empires.find_save(uid)] if save]

    if saves:
        neigbor_invader_response = {"errorType": 0, "userId": 1, "metadata": {"newPVE": 0},
                            "data": [invader_entry(k[1:]) for k, v in saves[0]['user_object']["pvp"]["invaders"].items() if k != "pve"]}
    else:
        neigbor_invader_response = {"errorType": 0, "userId": 1, "metadata": {"newPVE": 0},
                                    "data": []}
    return neigbor_invader_response


def neighbor_repel_challenge_response(params):
    save = next((save for save in get_saves() if
                 str(save['user_object']["userInfo"]["player"]["uid"]) == str(params[0])), None)
    invaders = save['user_object']["pvp"]["invaders"] if save else {}  # a neighbor island without a save: none

    neigbor_invader_response = {"errorType": 0, "userId": 1, "metadata": {"newPVE": 0},
                        "data": next((invader_entry(k[1:] + "_" + str(params[0])) for k, v in invaders.items() if k == "u" + str(params[1])), None)}
    return neigbor_invader_response


def buy_crew_repel_position_response(invader_uid):
    """TBuyCrewRepelPosition(m_invaderID): PVPRepelGather.buyStaff(cost, index) takes the cash of the slot and puts
    Player.FAKE_PLAYER_ID "-1" in the invasion's helpers, PVPManager.getSocialHelpersForInvasion: pvp.invaders
    ["u" + uid].hIDs, filled up with null to the PVPFriendAssist crew's numPositions. The cost is
    getCrewTemplateCost("PVPFriendAssist"): no crewCostTemplate for that crew, so 1. Every slot can be bought
    (CrewManager.gateByUnbuyableSlots only with empire_crew_slot_no_purchase 2, which the server does not set). The
    index of the slot is not sent: the first free one is taken."""
    meta = {"newPVE": 0}
    invasion = session['user_object']["pvp"]["invaders"].get("u" + str(invader_uid))
    template = next(t for t in game_settings['settings']['crewTemplates']['crewTemplate']
                    if t['-crew'] == "PVPFriendAssist" and '-experiment' not in t)
    positions = len(template["position"])
    if invasion is None:
        print("WARNING: no invasion of", invader_uid, "for buyCrewRepelPosition. Ignoring.")
    else:
        helpers = list(invasion.get("hIDs") or [])
        helpers += [None] * (positions - len(helpers))
        if None in helpers:
            helpers[helpers.index(None)] = "-1"
            invasion["hIDs"] = helpers
            costs = [int(c['-slotcost']) for c in simple_list(game_settings['settings']['crewCostTemplates']
                                                                ['crewCostTemplate'])
                     if c['-crew'] == "PVPFriendAssist" and '-experiment' not in c]
            session['user_object']["userInfo"]["player"]["cash"] -= costs[0] if costs else 1
    return {"errorType": 0, "userId": 1, "metadata": meta, "data": []}


def accept_friend_repel_response(invader_uid):
    accept_friend_repel_response = {"errorType": 0, "userId": 1, "metadata": {"newPVE": 0},
                        "data": []}

    session['user_object']["pvp"]["invaders"].pop("u" + str(invader_uid), None)  # already gone: nothing to do
    return accept_friend_repel_response


def reject_friend_repel_response(invader_uid):
    reject_friend_repel_response = {"errorType": 0, "userId": 1, "metadata": {"newPVE": 0},
                        "data": []}

    session['user_object']["pvp"]["invaders"].get("u" + str(invader_uid), {}).pop("dID", None)
    return reject_friend_repel_response


def cancel_unstarted_challenge_response():
    cancel_unstarted_invasions()
    cancel_unstarted_challenge_response = {"errorType": 0, "userId": 1, "metadata": {"newPVE": 0},
                        "data": []}

    return cancel_unstarted_challenge_response


def invader_entry(id):
    response = {"state": 0,
                "status": 0,
                "pFID": "",
                "eFID": "fleet1_" + id,
                "eID": id,
                "isAI": False,
                "isPVE": False,
                "isAssist": False
                }
    return response


def zlingshot_response():
    zlingshot_response = {"errorType": 0, "userId": 1, "metadata": {"newPVE": 0},
                          "data": {}}
    return zlingshot_response


def recent_response():
    recent_response = {"errorType": 0, "userId": 1, "metadata": {"newPVE": 0},
                       "data": []}
    return recent_response


def friend_info_response():
    friend_info_response = {"errorType": 0, "userId": 1, "metadata": {"newPVE": 0},
                            "data": {"nonAppFriends": [
                                ]}}
    return friend_info_response


def tutorial_response(step, sequence, endpoint):
    meta = {"newPVE": 0}
    qz = {"name": "Q0516", "complete": True, "expired": False, "progress": [1], "completedTasks": 1}
    qz_cadets_start = {"name": "Q0531", "complete": False, "expired": False, "progress": [0], "completedTasks": 0}
    # complete cadets?
    qz_cadets_start = {"name": "Q0531", "complete": False, "expired": False, "progress": [0], "completedTasks": 0}
    qz_cadets_done = {"name": "Q0531", "complete": True, "expired": False, "progress": [1], "completedTasks": 1}
    qz_invasion_start = {"name": "Q6016", "complete": False, "expired": False, "progress": [0], "completedTasks": 0}
    qz_invasion_done = {"name": "Q6016", "complete": True, "expired": False, "progress": [1], "completedTasks": 1}
    flag_Q1098_start = {"name": "Q1098", "complete": False, "expired": False, "progress": [0], "completedTasks": 0}
    flag_Q1098_done = {"name": "Q1098", "complete": True, "expired": False, "progress": [1], "completedTasks": 1}
    cadets_Q0611_start = {"name": "Q0611", "complete": False, "expired": False, "progress": [0], "completedTasks": 0}
    cadets_Q0611_done = {"name": "Q0611", "complete": True, "expired": False, "progress": [1], "completedTasks": 1}
    flag_Q6011_start = {"name": "Q6011", "complete": False, "expired": False, "progress": [0], "completedTasks": 0}
    flag_Q6011_done = {"name": "Q6011", "complete": True, "expired": False, "progress": [1], "completedTasks": 1}

    sergeant_Q0671_start = {"name": "Q0671", "complete": False, "expired": False, "progress": [0, 0],
                            "completedTasks": 0}  # after 6011
    sergeant_Q0671_done = {"name": "Q0671", "complete": True, "expired": False, "progress": [1, 1], "completedTasks": 2}
    flag_Q0591_start = {"name": "Q0591", "complete": False, "expired": False, "progress": [0], "completedTasks": 0}
    flag_Q0591_done = {"name": "Q0591", "complete": True, "expired": False, "progress": [1], "completedTasks": 1}
    farm_Q0571_start = {"name": "Q0571", "complete": False, "expired": False, "progress": [0, 0], "completedTasks": 0}
    farm_Q0571_done = {"name": "Q0571", "complete": True, "expired": False, "progress": [1, 1], "completedTasks": 2}
    corn_Q0521_start = {"name": "Q0521", "complete": False, "expired": False, "progress": [0], "completedTasks": 0}
    corn_Q0521_done = {"name": "Q0521", "complete": True, "expired": False, "progress": [1], "completedTasks": 1}
    parliament_Q0691_start = {"name": "Q0691", "complete": False, "expired": False, "progress": [0],
                              "completedTasks": 0}
    parliament_Q0691_done = {"name": "Q0691", "complete": True, "expired": False, "progress": [1], "completedTasks": 1}

    # if step == 'tut_step_placeBarracksServer':
    #     meta['QuestComponent'] = [qz, qz_cadets_start]
    # if step == 'tut_step_cadetsComplete':
    #     pass
    # handle_quest_progress(meta, progress_action("build")) build is covered
    # meta['QuestComponent'] = [qz_cadets_done, qz_invasion_start]  #what starts invasion?
    ## meta["newPVE"] = {"status": 2, "pos": "60,63,0", "villain":"v18", "quest":"Q6016"}
    # if step == 'tut_step_firstInvasionEnd':
    # if step == 'tut_step_postFirstInvasionResumeQuests':
    #     handle_quest_progress(meta, progress_action(
    #         "fight"))
    # meta['QuestComponent'] = [qz_invasion_done,flag_Q1098_start,cadets_Q0611_start]
    #  meta["newPVE"] = {"status": 2, "pos": "60,66,0", "villain":"v18", "quest":"Q6016"}  #contineous battle mode experience QT01_05b_2
    # if step == 'tut_step_placeFlagQuestDialog':
    #     meta['QuestComponent'] = [flag_Q1098_done, flag_Q6011_start]

    # if step == 'tut_step_placeFlagWaitForInventoryOpen':   # sometimes one of them is skipped?
    #     meta['QuestComponent'] = [flag_Q1098_done, flag_Q6011_start]
    # if step == 'tut_step_placeFlagEnd':
    #     meta['QuestComponent'] = [flag_Q6011_done, sergeant_Q0671_start, flag_Q0591_start]
    # if step == 'tut_step_buildFarm':  #after cadets placed?
    #     meta['QuestComponent'] = [cadets_Q0611_done, sergeant_Q0671_start] #possibly already done by this point see if it doesn't redo quests already done
    # if step == 'tut_step_placeHouseEnd':  #after cadets placed?
    #     meta['QuestComponent'] = [flag_Q0591_done, farm_Q0571_start]
    # if step == 'tut_step_placeFarmEnd':  #after cadets placed?
    #     meta['QuestComponent'] = [farm_Q0571_done, corn_Q0521_start, parliament_Q0691_start, sergeant_Q0671_start]
    #
    if step == 'tut_step_inviteFriendsEndPauseTutorial':
        handle_quest_progress(meta, progress_neighbor_count())

    merge_quest_progress(meta['QuestComponent'] if 'QuestComponent' in meta else [], session['quests'], "session quest")
    session['user_object']["userInfo"]["player"]["tutorialProgress"] = step  # TODO: revert step when loading if needed

    report_tutorial_step(step, meta['QuestComponent'] if 'QuestComponent' in meta else None, meta['newPVE'], sequence,
                         endpoint)
    tutorial_response = {"errorType": 0, "userId": 1, "metadata": meta,
                         "data": []}
    return tutorial_response


#def perform_world_response(step, supplied_id, position, item_name, reference_item, from_inventory, elapsed, cancel, req2):
def first_param(params):
    """The step's m_params: TWorldState.signedWorldAction(step, ...rest) sends the rest as a list
    (addChecksumToParams walks it by .length), so an object m_params arrives as [m_params]; a missing one as [] or
    [null]. An object as such is taken too."""
    extra = params[2] if len(params) > 2 else None
    if isinstance(extra, list):
        return extra[0] if extra else None
    return extra


def perform_world_response(params):

    step=params[0]
    if step == "finishBuildable":  # TFinishBuildable sends no third parameter
        return finish_buildable_response(params[1].id)
    if step == "visitorSpeedup":  # TVisitorHelpSpeedup: [{neighborID, elapsed}], not read here
        meta = {"newPVE": 0}
        visitor_speedup(params[1].id, meta)
        return {"errorType": 0, "userId": 1, "metadata": meta, "data": {"id": params[1].id}}
    if step in mayhem.STEPS:
        return mayhem.action_response(step, params[1].id, first_param(params) or {},
                                      {"newPVE": 0})
    if step in world_games.STEPS:  # [{code}] or [null]
        return world_games.action_response(step, params[1].id, first_param(params), {"newPVE": 0})
    if step in le_factory.STEPS:  # [null] (extendTime) or [{unitCode}]
        return le_factory.action_response(step, params[1].id, first_param(params), {"newPVE": 0})
    if step == defense_tower.STEP:  # [{buy}]
        return defense_tower.action_response(step, params[1].id, first_param(params), {"newPVE": 0})
    if settings.neighborhood and step in neighborhood.STEPS:  # the Neighborhood's four steps (flag off: generic path)
        return neighborhood.action_response(step, params[1].id, params[2], {"newPVE": 0})
    if warehouses.handles(step, params):  # "add" is also the market's step: told apart by the target's item
        return warehouses.action_response(step, params[1], params[2], {"newPVE": 0})
    supplied_id=params[1].id
    position=params[1].position
    item_name=params[1].itemName

    reference_item=params[2][0].get('referenceItem') if len(params[2]) > 0 else None
    from_inventory=params[2][0].get('isGift') if len(params[2]) > 0 else None
    elapsed=params[2][0].get('elapsed') if len(params[2]) > 0 else None
    cancel=params[2][0].get('cancel') if len(params[2]) > 0 else None
    req2=params[2][0] if len(params[2]) > 0 else None
    index_ref=params[2][0] if len(params[2]) > 0 else None

    print("this is step",step, supplied_id, position)

    id = supplied_id
    if step == "place":
        session['user_object']["userInfo"]["world"]["globalObjectId"] += 1  # for place only!
        id = session['user_object']["userInfo"]["world"]["globalObjectId"]
        session['user_object']["userInfo"]["world"]["objects"].append({
            "id": id,
            "itemName": item_name,
            "position": position,
            "referenceItem": reference_item,
            "state": 0
        })

    # cur_object = lookup_object(id)
    # print("cur_object used:"`, repr(cur_object))
    #
    #
    # game_item = lookup_item(item_name)
    # print("item used:", repr(game_item))
    #
    # state_machine = lookup_state_machine(game_item['stateMachineValues']['-stateMachineName'])
    # print("state_machine used:", repr(state_machine))
    # state = lookup_state(state_machine, cur_object['state'])
    # print("cur state:", repr(state))
    # next_click_state = lookup_state(state_machine, state['-clickNext']) # not all states have this!! end states? autostate after time?
    # print("next_click_state:", repr(next_click_state))
    meta = {"newPVE": 0}
    print(step)
    if step in event_buildings.COLLECT_STEPS:
        return event_buildings.collect_response(step, id, meta)
    if step in titan_lab.STEPS:
        return titan_lab.action_response(step, id, req2, meta)
    if step == bounty_center.STEP:
        return bounty_center.action_response(step, id, req2, meta)
    if step in ["setState", "clear", "move", "speedUp", "add", "list", "remove", "staffPosition",
                "decoCrewBuyOnce"] and \
            not any(e['id'] == id for e in session['user_object']["userInfo"]["world"]["objects"]):
        # client can refer to an object that is already gone (e.g. double click); don't crash the request
        print("WARNING: Object", id, "not found for", step + ". Ignoring.")
        data = [] if step in ["list", "remove"] else {"id": id}  # same shape as the normal response for the step
        return {"errorType": 0, "userId": 1, "metadata": meta, "data": data}
    if step == "setState":
        warehouses.before_set_state(id, reference_item, meta)  # a warehouse's upgrade
    if step in ["place", "setState"]:
        click_next_state(True, id, meta, step, reference_item, cancel=cancel)  # place & setstate only

    if step == "setState":
        if lookup_object(id)["referenceItem"] is None and reference_item is not None:
            ref_item = lookup_item_by_code(reference_item.split(":")[0])
            if item_name == "Mastery Factory 01" and int(ref_item.get("masteryTokenCost","0"))> 0:
                session['user_object']["userInfo"]["player"]["inventory"]["items"]["VTK"] -= int(ref_item["masteryTokenCost"])
            else:
                costs = ref_item.get("cost") or {}
                # DialogState.buy: Player.buyItem(item, useCash = GameItem.usesCashOnly) -- cash when the item costs
                # cash and no resource (research upgrades XR/XS/TS, the _EP contracts), else its resources. The
                # client pays it locally only; without this the cash came back after a reload.
                amount = lambda v: float(str(v or 0).split("|")[0] or 0)  # do_costs reads "a|b" as a
                if amount(costs.get("-cash")) and not any(amount(v) for k, v in costs.items() if k != "-cash"):
                    do_costs({"-cash": costs["-cash"]})
                else:
                    do_costs({k: v for k, v in costs.items() if k != "-cash"})
        lookup_object(id)["referenceItem"] = reference_item
        event_buildings.after_state_change(lookup_object(id), meta)

    if step == "clear":
        session['user_object']["userInfo"]["world"]["objects"].remove(lookup_object(id))
        print("Object", id, "removed")

    if step == "move":
        lookup_object(id)["position"] = position
        print("Object", id, "moved to", position)

    if step == "place":
        if not from_inventory and le_factory.factory_build(item_name):
            pass  # built from the factory's parts: the client charges no cash
        elif not from_inventory:
            costs = lookup_item_by_name(item_name).get("cost") or {}
            if "-unitClass" in lookup_item_by_name(item_name):
                do_costs({k: v for k, v in costs.items() if k == "-cash"})
            else:
                do_costs(costs)
        else:
            item = lookup_item_by_name(item_name)
            item_inventory = session['user_object']["userInfo"]["player"]["inventory"]["items"]

            if item['-code'] in item_inventory:
                item_inventory[item['-code']] -= 1
                if item_inventory[item['-code']] <= 0:
                    del item_inventory[item['-code']]
                print("Placing", item_name + "(" + item['-code'] + ")", "from inventory")
            else:
                print("ERROR: Placing", item_name + "(" + item['-code'] + ")",
                      "from inventory but not in inventory. Ignoring for now.")

    if step == "speedUp":
        # AutoDialogState.onFinish: player.buyItem(the speedup item, useCash true), then TSpeedup
        session['user_object']["userInfo"]["player"]["cash"] -= speedup_cost(lookup_object(id), elapsed)
        click_next_state(False, id, meta, step, reference_item, speed_up=True)

    if step == "add":
        market = lookup_object(id)
        refund_market_order(market)
        place_market_order(market, req2, meta)

    perform_world_response = {"errorType": 0, "userId": 1, "metadata": meta,
                              "data": {"id": id}}
    if step == "list":
        market = lookup_object(id)
        # perform_world_response["data"].update(session['market'].get(str(id), {}))
        perform_world_response["data"] = [market]
        # perform_world_response["data"][0]["id"] = id

    if step == "remove":
        market = lookup_object(id)
        perform_world_response["data"] = ["success"]  #  TODO fail if bought
        refund_market_order(market)

    if step == "sell":
        # TSell sends the sold object's own save object (TWorldState.modifiedData(m_save)): its id and position. Objects
        # can share a position (a wall put on a rock or a tree), so the position alone could delete the wrong one and
        # the sold building came back after a reload. The object with both the id and the position is sold; if there
        # is none (an id the save does not have), the first object on the position, as before.
        objects = session['user_object']["userInfo"]["world"]["objects"]
        exact = supplied_id is not None and \
            any(o.get("id") == supplied_id and o['position'] == position for o in objects)
        for i in range(len(objects)):
            if objects[i]['position'] == position and (not exact or objects[i].get("id") == supplied_id):
                sold = session['user_object']["userInfo"]["world"]["objects"][i]
                session['user_object']["userInfo"]["world"]["resources"]["coins"] += sell_price(
                    lookup_item_by_name(sold["itemName"]))  # GMSell.executeSell: player.coins += sellPrice
                del session['user_object']["userInfo"]["world"]["objects"][i]
                break
        # list1 = session['user_object']["userInfo"]["world"]["objects"]
        # session['user_object']["userInfo"]["world"]["objects"] = list(filter(lambda i: i['position'] != position), list1)

    if step == "staffPosition":
        crewTemplate = lookup_crew_template(item_name)
        num_slots = len(crewTemplate["position"])
        decoration = lookup_object(id)

        # TODO Crew index position is given, but not used.
        position_index = index_ref['index']

        current_crew = decoration.get("crewInfo", [])
        new_crew = current_crew + ["-1"]
        decoration["crewInfo"] = new_crew[:num_slots]
        neighborhood.after_staff_position(decoration, current_crew, meta)  # takes the cash of a Neighborhood place

        print("staffing")

    if step == "decoCrewBuyOnce":
        crewTemplate = lookup_crew_template(item_name)
        num_slots = len(crewTemplate["position"])
        decoration = lookup_object(id)

        decoration["crewInfo"] = ["-1"] * num_slots
        print("staffing full")

    if step == "randomRewards":
        print(lookup_item_by_name(item_name).get("-code", 0))
        item_info = randomReward(lookup_item_by_name(item_name).get("-code", 0))
        item_code = item_info[0]
        item_amount = item_info[1]
        item_type = item_info[2]
        perform_world_response["data"]["data"] = {}
        perform_world_response["data"]["data"]["type"] = item_type
        perform_world_response["data"]["data"]["item"] = item_code
        perform_world_response["data"]["data"]["count"] = item_amount
        if item_type == "item":
            if item_code not in session['user_object']["userInfo"]["player"]["inventory"]["items"]:
                session['user_object']["userInfo"]["player"]["inventory"]["items"][item_code] = item_amount
            else:
                session['user_object']["userInfo"]["player"]["inventory"]["items"][item_code] += item_amount
        elif item_type == "cash":
            session['user_object']["userInfo"]["player"]["cash"] += item_amount
        else:
            session['user_object']["userInfo"]["world"]['resources']["coins"] += item_amount

    print("perform_world_response", repr(perform_world_response))
    return perform_world_response


UNIT_IN_MARKET = 2  # WorldUnitManager.<cinit>: UNIT_AVAILABLE 0, UNIT_IN_FLEET 1, UNIT_IN_MARKET 2


def unit_data(world_object):
    data = world_object.get("data")
    return data if isinstance(data, dict) else {}


def market_units(code, held):
    """The island's world objects of a unit code, held by a market or free. After a reload the client sees a unit as
    held from its saved data.unit (WorldUnitComponent.<init>: m_type = m_object.data.unit; onAdd holds it)."""
    names = {item['-name'] for item in game_settings['settings']['items']['item'] if item.get('-code') == code}
    return [world_object for world_object in session['user_object']["userInfo"]["world"]["objects"]
            if world_object.get("itemName") in names and
            (unit_data(world_object).get("unit") == UNIT_IN_MARKET if held else not unit_data(world_object).get("unit"))]


def hold_market_units(code, units):
    """MarketHost.removeInventoryItem: the island's free units of the code first (WorldUnitManager.holdUnit(code,
    UNIT_IN_MARKET), stored here as data.unit), the rest from the inventory, only if it has that many. Returns how
    many were taken."""
    free = market_units(code, False)[:units]
    for world_object in free:
        world_object["data"] = dict(unit_data(world_object), unit=UNIT_IN_MARKET)
    rest = units - len(free)
    items = session['user_object']["userInfo"]["player"]["inventory"]["items"]
    taken = len(free)
    if rest > 0 and items.get(code, 0) >= rest:
        items[code] -= rest
        taken += rest
    print("Market: holding", code, len(free), "on the island,", taken - len(free), "from the inventory")
    return taken


def return_market_units(code, units):
    """MarketHost.returnInventoryItem: back to the island's held units of the code first (releaseUnit), the rest
    to the inventory."""
    held = market_units(code, True)[:units]
    for world_object in held:
        world_object["data"].pop("unit")
        if not world_object["data"]:
            del world_object["data"]
    rest = units - len(held)
    if rest > 0:
        items = session['user_object']["userInfo"]["player"]["inventory"]["items"]
        items[code] = items.get(code, 0) + rest
    print("Market: returning", code, len(held), "to the island,", rest, "to the inventory")


def market_order_units(units):
    """A count of units as the client sends it (an int); anything else counts as none."""
    try:
        return max(0, int(units))
    except (TypeError, ValueError):
        return 0


def refund_market_order(market):
    world = session['user_object']["userInfo"]["world"]
    resources = world['resources']
    if market.get("type") == "resource":
        standard_resources = ["coins", "oil" , "wood", "aluminum", "copper", "gold", "iron", "uranium"]
        resources[standard_resources[int(market["item"])]] += market["units"]
        print("Market: Refunded", standard_resources[int(market["item"])] + ":", str(market["units"]) +
              "(" + str(resources[standard_resources[int(market["item"])]]) + ")")
    elif market.get("type") == "buildable":
        # only what this server took: orders saved before it took units ("Can't reserve") hold none
        return_market_units(market["item"], market_order_units(market.get("reserved")))
    else:
        print("TODO: Can't refund market type", market.get("type"), "yet")
    market["type"] = None
    market["item"] = None
    market["units"] = None
    market.pop("reserved", None)


def place_market_order(market, order, meta):
    world = session['user_object']["userInfo"]["world"]
    resources = world['resources']
    if order["type"] == "resource":
        standard_resources = ["coins", "oil", "wood", "aluminum", "copper", "gold", "iron", "uranium"]
        resources[standard_resources[int(order["item"])]] -= order["units"]
        print("Market: Order placed & removed", standard_resources[int(order["item"])] + ":", str(order["units"])
              + "(" + str(resources[standard_resources[int(order["item"])]]) + ")")
        handle_quest_progress(meta, progress_market_added_count(order["units"]))
    elif order["type"] == "buildable":
        market["reserved"] = hold_market_units(order["item"], market_order_units(order["units"]))
    else:
        print("TODO: Can't reserve market type", order.get("type"), "yet")
    market["type"] = order["type"]
    market["item"] = order["item"]
    market["units"] = order["units"]


def neighbor_suggestion_response():
    neighbor_suggestion_response = {"errorType": 0, "userId": 1, "metadata": {"newPVE": 0},
                                    "data": get_suggested_friends()}
    return neighbor_suggestion_response


def seen_flag_response(flag):
    seen_flags = session['user_object']["userInfo"]["player"]["seenFlags"]

    seen_flags[flag] = seen_flags.get(flag, 0) + 1

    seen_flag_response = {"errorType": 0, "userId": 1, "metadata": {"newPVE": 0},
                          "data": []}
    return seen_flag_response


def random_fleet_challenge_response(host_uid):
    unit_user = "U01,,,,"
    unit = "U01,,,,"

    # user_fleet = {
    #     "type": "army",
    #     "uid": "0",
    #     "name": "FleetName",
    #     "status": 0,
    #     "target": "",
    #     "consumables": [],
    #     "inventory": [],
    #     "playerLevel": 1,
    #     "specialBits": None,
    #     "lost": None,
    #     "lastUnitLost": None,
    #     "lastIndexLost": None,
    #     "allies": None,
    #     "battleTarget": None,
    #     "battleTimestamp": None,
    #     "ransomRandom": None,
    #     "ransomResource": None,
    #     "ransomAmount": None,
    #     "units": [
    #         unit_user,
    #
    #               ],  # only one unit for tutorial [unit, unit, unit],
    #     "store": [0],  # [0, 0, 0],
    #     "fleets": None,
    #     "upgrades": None,
    #     "hp": None
    # }

    save = bot_empires.find_save(host_uid)
    defender_fleet = save['user_object']["pvp"]["invaders"]["u" + str(get_zid())]["defender_fleet"]

    subtype = lookup_item_by_code(defender_fleet[0].split(',')[0])["-subtype"]

    fleet = {
        "type": subtype,
        "uid": host_uid,
        "name": "FleetName",
        "status": 0,
        "target": "",
        "consumables": [],
        "inventory": [],
        # the client sizes Titans by this level (UnitItem.getXmlStrength), the server by the player's
        "playerLevel": int(session['user_object']["userInfo"]["player"]["level"]),
        "specialBits": None,
        "lost": None,
        "lastUnitLost": None,
        "lastIndexLost": None,
        "allies": None,
        "battleTarget": None,
        "battleTimestamp": None,
        "ransomRandom": None,
        "ransomResource": None,
        "ransomAmount": None,
        "units": defender_fleet,
        "store": [0],  # [0, 0, 0],
        "fleets": [],
        "upgrades": None,
        "hp": None,
        "invader": False
    }

    register_fleetname_fleet(fleet)

    random_fleet_challenge_response = {"errorType": 0, "userId": 1, "metadata": {"newPVE": 0},
                                       "data": {
                                           "state": 0,
                                           "challengerFleet": fleet,
                                           "challengeInfo": {"status": 0, "state": 1},
                                           "maxUnits": 5
                                       }}
    return random_fleet_challenge_response


def random_enemy_fleet_challenge_response(enemy_fleet_id):
    unit_user = "U01,,,,"
    unit = "U01,,,,"

    # user_fleet = {
    #     "type": "army",
    #     "uid": "0",
    #     "name": "FleetName",
    #     "status": 0,
    #     "target": "",
    #     "consumables": [],
    #     "inventory": [],
    #     "playerLevel": 1,
    #     "specialBits": None,
    #     "lost": None,
    #     "lastUnitLost": None,
    #     "lastIndexLost": None,
    #     "allies": None,
    #     "battleTarget": None,
    #     "battleTimestamp": None,
    #     "ransomRandom": None,
    #     "ransomResource": None,
    #     "ransomAmount": None,
    #     "units": [
    #         unit_user,
    #
    #               ],  # only one unit for tutorial [unit, unit, unit],
    #     "store": [0],  # [0, 0, 0],
    #     "fleets": None,
    #     "upgrades": None,
    #     "hp": None
    # }

    placeholder_fleet = [format_player_fleet("PT24"), format_player_fleet("PT23"), format_player_fleet("PT02"), format_player_fleet("PT22"), format_player_fleet("PT12")]

    if len(enemy_fleet_id.split("_")) <= 2:
        attacker_fleet = session['user_object']["pvp"]["invaders"]["u" + enemy_fleet_id.split("_")[1]].get('attacker_fleet', placeholder_fleet)
    else:
        [save] = [save for save in get_saves() if
                  str(save['user_object']["userInfo"]["player"]["uid"]) == str(enemy_fleet_id.split("_")[2])]
        attacker_fleet = save['user_object']["pvp"]["invaders"]["u" + enemy_fleet_id.split("_")[1]].get('attacker_fleet', placeholder_fleet)

    subtype = lookup_item_by_code(attacker_fleet[0].split(',')[0])["-subtype"]

    fleet = {
        "type": subtype,
        "uid": enemy_fleet_id.split("_")[1],
        "invaded_uid": enemy_fleet_id.split("_")[2] if len(enemy_fleet_id.split("_")) > 2 else None,
        "name": "FleetName",
        "status": 0,
        "target": "",
        "consumables": [],
        "inventory": [],
        # the client sizes Titans by this level (UnitItem.getXmlStrength), the server by the player's
        "playerLevel": int(session['user_object']["userInfo"]["player"]["level"]),
        "specialBits": None,
        "lost": None,
        "lastUnitLost": None,
        "lastIndexLost": None,
        "allies": None,
        "battleTarget": None,
        "battleTimestamp": None,
        "ransomRandom": None,
        "ransomResource": None,
        "ransomAmount": None,
        "units": attacker_fleet,  # [unit,unit,unit,unit,unit],  # only one unit for tutorial [unit, unit, unit],
        "store": [0],  # [0, 0, 0],
        "fleets": [],
        "upgrades": None,
        "hp": None,
        "invader": True
    }

    register_fleetname_fleet(fleet)

    random_enemy_fleet_challenge_response = {"errorType": 0, "userId": 1, "metadata": {"newPVE": 0},
                                       "data": {
                                           "state": 0,
                                           "challengerFleet": fleet,
                                           "challengeInfo": {"status": 0, "state": 1},
                                           "maxUnits": 5
                                       }}
    return random_enemy_fleet_challenge_response


def load_challenge_response(param):
    load_challenge_response = {"errorType": 0, "userId": 1, "metadata": {"newPVE": 0},
                               "data": {"eFID": "pve", "state": 1}}  # CHALLENGE_STATE_IN_PROGRESS

    session["fleets"][param['challengeeFleet']['name']] = param['challengeeFleet']['units']
    print("Challenge Player fleet:", param['challengeeFleet']['units'])

    return load_challenge_response


def occupation_place_response(params):
    cancel_unstarted_invasions()

    save = bot_empires.find_save(params[0])
    occupied_objects = lookup_objects_save_by_position(save, params[1], params[2], 5)
    # todo defenders from larger area?
    # occupied_objects_double = lookup_objects_save_by_position(save, params[1] - 3, params[2] - 3, 11)
    occupied_items = [lookup_item_by_name(e["itemName"]) for e in occupied_objects]
    defense_units = [e for e in occupied_items if "unit" in e]
    defense_units.sort(key=lambda e: int(e["unit"].get("-strength", "1000")), reverse=True)

    subtype = defense_units[0]["-subtype"] if defense_units else "army"

    defense_units = [e for e in defense_units if e["-subtype"] == subtype]

    defense_units = defense_units[:5]

    defense_fleet = [format_player_fleet(e["-code"]) for e in defense_units][:5]

    if save.get("bot"):
        defense_fleet = bot_empires.defense_fleet(bot_empires.lookup_bot(params[0]))
    elif not defense_fleet:
        defense_fleet = [format_player_fleet("PT24"), format_player_fleet("PT23"), format_player_fleet("PT02"), format_player_fleet("PT22"), format_player_fleet("PT12")]
    else:
        defense_fleet = (defense_fleet + [format_player_fleet("U01" if subtype == "army" else ("U43" if subtype == "navy" else "U66"))] * 2)[:5]

    save['user_object']["pvp"]["invaders"]["u" + str(get_zid())] = {
        "ts": datetime.now().timestamp(),
        "pillTS": datetime.now().timestamp(),
        "status": 1,
        "pos":  str(params[1]) + "," + str(params[2]),
        "size": 5,
        "chID": str(get_zid()),
        "defender_fleet": defense_fleet
    }
    bot_empires.store_save(save)

    meta = {"newPVE": 0}
    defense_tower.after_occupation(meta)
    occupation_place_response = {"errorType": 0, "userId": 1, "metadata": meta,
                      "data": []}
    return occupation_place_response


def pillage_response(params):
    save = bot_empires.find_save(params[0])
    # occupied_objects = lookup_objects_save_by_position(save, params[1], params[2], 5)
    # occupied_items = [lookup_item_by_name(e["itemName"]) for e in occupied_objects]
    # defense_units = [e for e in occupied_items if "unit" in e]
    # defense_units.sort(key=lambda e: int(e["unit"].get("-strength", "1000")), reverse=True)
    # defense_units = defense_units[:5]

    save['user_object']["pvp"]["invaders"]["u" + str(get_zid())]["pillTS"] = datetime.now().timestamp()
    bot_empires.store_save(save)

    pillage_response = {"errorType": 0, "userId": 1, "metadata": {"newPVE": 0},
                      "data": []}
    return pillage_response



def generic_string_response(param):
    meta = {"newPVE": 0}
    handle_quest_progress(meta, all_lambda(progress_action("genericString"),
                                           progress_parameter_equals("_string", str(param))))

    generic_string_response = {"errorType": 0, "userId": 1, "metadata": meta,
                               "data": []}
    return generic_string_response


def streak_bonus_response(param):
    meta = {"newPVE": 0}

    do_rewards("Streak", {"_type": "coins", "_count": param["amount"]}, meta)

    streak_bonus_response = {"errorType": 0, "userId": 1, "metadata": meta,
                             "data": []}
    return streak_bonus_response


def world_name_response(name):
    world_name_response = {"errorType": 0, "userId": 1, "metadata": {"newPVE": 0},
                           "data": []}
    session['user_object']["userInfo"]["worldName"] = name

    return world_name_response


def update_roads_response(roads, count=0):
    """TRoadBuy(roadList, count) -> WorldService.updateRoads. RoadTileSetManager.addSegmentHelper sends it for a new
    segment (count > 0) and then Player.buyItem(the Road item, false): its cost once (quantity defaults to 1; buy xp
    is 0 with buyXpGainRatio=0, buyXpGainMin=0). clearAllRoads sends count 0 and buys nothing; moveRoad and sellRoad
    only store the roads."""
    session["user_object"]["userInfo"]["world"]["roadData"] = roads
    if count:
        do_costs(lookup_item_by_name("Road").get("cost", {}))
    update_roads_response = {"errorType": 0, "userId": 1, "metadata": {"newPVE": 0},
                             "data": []}
    return update_roads_response


def stream_publish_response(params):
    meta = {"newPVE": 0}
    handle_quest_progress(meta, progress_feed(params[0]))
    stream_publish_response = {"errorType": 0, "userId": 1, "metadata": meta,
                               "data": []}
    return stream_publish_response


def finish_buildable_response(object_id):
    """Store.finishForCashConfirmed / onFinishClick: the remaining parts are bought first (PartsGather.buyAllParts ->
    TBuyItems, buy_items_response), then TFinishBuildable and the building goes to its state machine's builtState
    (BuildingFSMComponent: setCurrentState(builtState))."""
    meta = {"newPVE": 0}
    world_object = next((o for o in session['user_object']["userInfo"]["world"]["objects"] if o["id"] == object_id),
                        None)
    if world_object is None:
        print("WARNING: Object", object_id, "not found for finishBuildable. Ignoring.")
    else:
        set_object_state(world_object, object_state_machine(world_object)[0]["-builtState"], "finishBuildable", meta)
        print("Finished", world_object["itemName"], world_object["id"], "-> state", world_object["state"])
    return {"errorType": 0, "userId": 1, "metadata": meta, "data": {"id": object_id}}


def expire_quest_response(quest_name):
    """TExpireAQuest(questName): sent by the client after the Raven Mayhem attack (TStopMayhemEvent: QMLS1,
    TResetParliament of a destroyed Parliament: QMLS2). The quest ends without its reward."""
    for quest in session['quests']:
        if quest['name'] == quest_name:
            quest["expired"] = True
    return {"errorType": 0, "userId": 1, "metadata": {"newPVE": 0}, "data": []}


def save_options_response(options):
    save_options_response = {"errorType": 0, "userId": 1, "metadata": {"newPVE": 0},
                             "data": []}
    session['user_object']["userInfo"]["player"]["options"] = options
    return save_options_response


def full_screen_response():
    meta = {"newPVE": 0}
    handle_quest_progress(meta, progress_action("fullscreen"))
    full_screen_response = {"errorType": 0, "userId": 1, "metadata": meta,
                            "data": []}
    return full_screen_response


def view_zoom_response(zoom):
    meta = {"newPVE": 0}
    handle_quest_progress(meta, all_lambda(progress_action("zoom"), progress_parameter_equals("_zoom", str(zoom))))
    view_zoom_response = {"errorType": 0, "userId": 1, "metadata": meta,
                          "data": []}
    return view_zoom_response


def load_world_response(params):
    meta = {"newPVE": 0}
    handle_quest_progress(meta, progress_action("visit"))

    print("world response. requested uid=", int(params[0]), session['user_object']["userInfo"]["player"]["uid"])
    if int(params[0]) == session['user_object']["userInfo"]["player"]["uid"]:
        ally = session['user_object']["userInfo"]
        # qc = session['quests']
        print("reloading user from save")
    else:
        ally = copy.deepcopy(init_user()["userInfo"])
        if int(params[0]) == STEELE_ID:
            ally["world"]["sizeX"] = 100
            ally["world"]["sizeY"] = 100
        ally["player"]["uid"] = int(params[0])
        if str(params[0]) in allies:
            if "objects" in allies[str(params[0])]:
                ally["world"]["objects"] = allies[str(params[0])]["objects"]
            if "roads" in allies[str(params[0])]:
                ally["world"]["roadData"] = allies[str(params[0])]["roads"]
            ##Added
            if "expansions" in allies[str(params[0])]:
                ally["expansions"] = allies[str(params[0])]["expansions"]
            if "worldName" in allies[str(params[0])]:
                ally["worldName"] = allies[str(params[0])]["worldName"]
            if "titanName" in allies[str(params[0])]:
                ally["titanName"] = allies[str(params[0])]["titanName"]
        else:
            save = bot_empires.find_save(params[0])
            ally["world"]["objects"] = save['user_object']["userInfo"]["world"]["objects"]
            ally["world"]["roadData"] = save['user_object']["userInfo"]["world"]["roadData"]
            ally["expansions"] = save['user_object']["userInfo"]["player"]["expansions"]
            ally["worldName"] = save['user_object']["userInfo"]["worldName"]
            ally["titanName"] = save['user_object']["userInfo"]["titanName"]
            ally["pvpInvaders"] = save['user_object']["pvp"]["invaders"]

        # ally["gf"] = False
        # ally["yimf"] = ""
        # ally["novisit"] = False
        # ally["globalPVP"] = {}
        # ally["nonFriendInfo"] = {}
        # ally["untendableObjIDs"] = []

        # ally["world"]["yimf"] = ""
    ally["pvpMode"] = params[2]
    ally["pvpImmunity"] = {"expTS": None}
    ally["visitorEnergy"] = 5

    load_world_response = {"errorType": 0, "userId": 1, "metadata": meta,
                           "data": ally}
    return load_world_response


def tend_ally_response(params):
    meta = {"newPVE": 0}
    handle_quest_progress(meta, progress_action("tending"))

    for save in get_saves():
        if save['user_object']["userInfo"]["player"]["uid"] == int(params[0]):
            if not save['user_object']["visitorHelpRequests"]:
                save['user_object']["visitorHelpRequests"] = {}
            if str(get_zid()) in save['user_object']["visitorHelpRequests"]:
                save['user_object']["visitorHelpRequests"][str(get_zid())] += "," + str(params[1])
            else:
                save['user_object']["visitorHelpRequests"][str(get_zid())] = str(params[1])
            store_session(save)
            click_next_state(False, params[1], meta, None, None, tending=True, save=copy.deepcopy(save), tend_type=params[2])

    tend_ally_response = {"errorType": 0, "userId": 1, "metadata": meta,
                          "data": []}
    return tend_ally_response


def accept_tend_ally_response(params):
    meta = {"newPVE": 0}
    for item in session['user_object']["visitorHelpRequests"][params[0]].split(","):
        if not any(o['id'] == int(item) for o in session['user_object']["userInfo"]["world"]["objects"]):
            continue  # sold or gone since the visit
        if is_visitor_speedup(lookup_object(int(item))):
            continue  # sped up by the client's visitorSpeedup that follows, not done here
        click_next_state(False, int(item), meta, None, None, playback_tend=True)

    del session['user_object']["visitorHelpRequests"][params[0]]

    accept_tend_ally_response = {"errorType": 0, "userId": 1, "metadata": meta,
                          "data": []}
    return accept_tend_ally_response


def decline_tend_ally_response(params):
    meta = {"newPVE": 0}

    del session['user_object']["visitorHelpRequests"][params[0]]

    decline_tend_ally_response = {"errorType": 0, "userId": 1, "metadata": meta,
                          "data": []}
    return decline_tend_ally_response


def add_fleet_response(param):
    meta = {"newPVE": 0}

    add_fleet_response = {"errorType": 0, "userId": 1, "metadata": meta,
                          "data": []}

    session["fleets"][param['name']] = param['units']
    if "allies" in param:
        session["fleets"]["ally_" + param['name']] = param['allies']
    print("Player fleet:", param['units'])
    return add_fleet_response

def buy_item_response(param):
    meta = {"newPVE": 0}
    print(param)
    buy_item(meta, param["code"], param["amount"])
    buy_item_response = {"errorType": 0, "userId": 1, "metadata": meta,
                      "data": []}
    return buy_item_response
    #TODO buy powerup in combact


def buy_item(meta, code, amount):
    item = lookup_item_by_code(code)
    player = session['user_object']["userInfo"]["player"]
    world = session['user_object']["userInfo"]["world"]
    resources = world['resources']
    # standard_resources = ["coins", "oil", "wood", "aluminum", "copper", "gold", "iron", "uranium"]
    # resources[standard_resources[int(market["item"])]] += market["units"]
    if item["-type"] == 'mercenary':
        print("Buying mercenary")
    elif item["-type"] == "expansion":  # not the expansion keys xk01 (consumable, subtype expansion): the client
        print("Buying expansion")        # puts those in the inventory (Player.buyGameItem -> addToInventory)
    elif "-resourceType" in item and item["-resourceType"] != "energy":
        resources[item["-resourceType"]] += amount * int(item.get("resourceYield", "1"))

        print("Buy: received", item["-resourceType"] + ":", str(amount) +
              "(" + str(resources[item["-resourceType"]]) + ")")
    else:
        # param["useCash"]
        item_inventory = session['user_object']["userInfo"]["player"]["inventory"]["items"]
        item_inventory[code] = item_inventory.get(code, 0) + amount
    costs = item.get("cost", {})
    if "-cash" in costs:
        player['cash'] -= get_cash_cost(item, amount)
    else:  # e.g. rare resources bought with coins (RS11-RS15)
        do_costs({k: str(int(v.split('|')[0]) * amount) for k, v in costs.items()})
    handle_quest_progress(meta, progress_buy_consumable(item))


def buy_back_response(param):
    """BattleBasePopup.buyBack / buyAllBack: Player.buyBackItems takes item.getModifiedCash(BuyBackManager
    costMultiplier(count, flawless)) cash for each unit (buyBackSettings is {}: the multiplier is 1, so the price of
    GameItem.getModifiedCash(1), which get_cash_cost has) and addToInventory(code) gives the unit. TBuyBack.data sends
    the unit in uic; "buy all" sends one call per unit with uic null (TBuyBack(null, isSurvivalMode)): the next unit
    the battle lost, as note_deaths remembers them."""
    code = param.get("uic")
    lost = session.get("lost_units") or []
    if code is None:
        if not lost:
            return dummy_response()
        code = lost[0]
    if code in lost:
        lost.remove(code)
        session["lost_units"] = lost
    item = lookup_item_by_code(code)
    player = session['user_object']["userInfo"]["player"]
    cost = get_cash_cost(item, 1) if "-cash" in item.get("cost", {}) else 0
    if player["cash"] < cost:  # BattleBasePopup checks Player.canBuyCash first: a request without the cash is not real
        print("Ignoring buyBack of", code, ": cash", player["cash"], "<", cost)
        return dummy_response()
    items = player["inventory"]["items"]
    items[code] = items.get(code, 0) + 1
    player["cash"] -= cost
    return dummy_response()


def revive_units_response(param):
    """CombatBarUIItem.onClickShowRevivePopup: Player.reviveItems takes item.getModifiedCash(BattleManager
    reviveUnitMultiplier) cash for the unit that died last (experiment empire_combat_revive_unit: variant 3 gives 1,
    4 gives 1.2, 5 gives 1.5, the others 100), Fleet.reviveUnits puts it back into the fleet with its full strength;
    TReviveUnits.data sends the fleet and the codes in units."""
    variant = int(session['user_object'].get("experiments", {}).get("empire_combat_revive_unit", 0) or 0)
    multiplier = {3: 1, 4: 1.2, 5: 1.5}.get(variant, 100)
    player = session['user_object']["userInfo"]["player"]
    for code in param.get("units") or []:
        item = lookup_item_by_code(code)
        cost = get_cash_cost(item, multiplier) if "-cash" in item.get("cost", {}) else 0
        if player["cash"] < cost:  # onClickShowRevivePopup checks Player.canBuyCash first
            print("Ignoring reviveUnits of", code, ": cash", player["cash"], "<", cost)
            continue
        player["cash"] -= cost
        revive_unit(code)
    return dummy_response()


def buy_items_response(param):
    print(repr(param))
    meta = {"newPVE": 0}
    resource_Dict = dict(param["itemData"])
    for Res_code in resource_Dict:
        buy_item(meta, Res_code,resource_Dict[Res_code])
    buy_items_response = {"errorType": 0, "userId": 1, "metadata": {"newPVE": 0},
                      "data": []}
    return buy_items_response


def use_item_response(param):
    print(param)
    item_inventory = session['user_object']["userInfo"]["player"]["inventory"]["items"]
    item_inventory[param] -= 1
    # UI.tryUsePlayerEnergies adds the item's energyYield to the energy (not capped at energyMax) before it sends this
    session['user_object']["userInfo"]["player"]["energy"] += int(lookup_item_by_code(param).get("energyYield", 0))
    # ... and PlayerMana.give(manaYield), which adds only while the mana is below its cap (allowGive); the item is
    # taken either way
    mana_yield = int(lookup_item_by_code(param).get("manaYield", 0))
    mana = session['user_object']["userInfo"]["player"].setdefault("mana", {"value": 0})
    if mana_yield > 0 and mana.get("value", 0) < mana_cap(session['user_object']):
        mana["value"] = mana.get("value", 0) + mana_yield
    use_item_response = {"errorType": 0, "userId": 1, "metadata": {"newPVE": 0},
                      "data": []}

    return use_item_response



def mana_cap(user_object):
    """PlayerMana.updateCap: below manaStartingLevel the cap stays 0; above it
    min(maxcap, int((level - manaStartingLevel) / manaCapLevelJump) * manaCapLevelIncrease + start), where start and
    maxcap are exp_su_mana_maxcap_start / _max at the variant of empires_support_units_mana_maxcap
    (ExperimentsManager.getExperimentValue: values[variant] if there is one, the default 5 / 15 otherwise)."""
    gamesettings = game_settings['settings']['gamesettings']
    level = int(user_object["userInfo"]["player"]["level"])
    start_level = int(gamesettings.get('-manaStartingLevel', 0))
    if level < start_level:
        return 0
    variant = int(user_object.get("experiments", {}).get("empires_support_units_mana_maxcap", 0) or 0)

    mana_values = game_settings['settings'].get('manaValues') or {}  # <manaValues>, GameSettingsInit.getManaExperimentValues

    def value(key, default):
        values = mana_values[key].split(",") if mana_values.get(key) else []
        return int(values[variant]) if variant < len(values) else default
    steps = int((level - start_level) / int(gamesettings['-manaCapLevelJump']))
    return min(value('-exp_su_mana_maxcap_max', 15),
               steps * int(gamesettings['-manaCapLevelIncrease']) + value('-exp_su_mana_maxcap_start', 5))


def purchase_mana_refill_response():
    """BuyManaCard: the refill (MRX, ManaRefillItem) is cap - value mana (refillamount); Player.buyItem takes its cash,
    ManaRefillItem.cash = EnergyRefillItem.cash (ceil(amount * 1), no price tests) * ManaItem.getCashMultiplier
    (exp_su_mana_cost at the variant of empires_support_units_mana_cost, values[0] = 2 without one); then
    UI.tryUsePlayerEnergies gives the mana (PlayerMana.give, only below the cap) and, being a refill, sends no
    TUseItem but this call."""
    user = session['user_object']
    player = user["userInfo"]["player"]
    mana = player.setdefault("mana", {"value": 0})
    refill = mana_cap(user) - mana.get("value", 0)
    if refill > 0:
        variant = int(user.get("experiments", {}).get("empires_support_units_mana_cost", 0) or 0)
        costs = (game_settings['settings'].get('manaValues') or {}).get('-exp_su_mana_cost', "")
        costs = costs.split(",") if costs else []
        multiplier = float(costs[variant]) if variant < len(costs) else 1
        player["cash"] -= int(math.ceil(refill) * multiplier)
        mana["value"] = mana.get("value", 0) + refill
    return {"errorType": 0, "userId": 1, "metadata": {"newPVE": 0}, "data": []}


# TODO
def purchase_energy_refill_response(param):
    print(repr(param))

    player = session['user_object']["userInfo"]["player"]
    world = session['user_object']["userInfo"]["world"]
    resources = world['resources']

    # EnergyRefillItem: refillAmount = energyMax - energy, the client pays ceil(refillAmount * 1) cash for it (no
    # price tests); counted before the energy is filled, after it the refill would cost nothing
    refill = int(player['energyMax'] - player['energy'])
    player['energy'] += refill  # TODO put item in inventory (storable?)

    player['cash'] -= refill

    purchase_energy_refill_response = {"errorType": 0, "userId": 1, "metadata": {"newPVE": 0},
                      "data": []}
    return purchase_energy_refill_response


def buy_quest_task_response(param):
    print(param,type(param))
    
    # reqq.params[2][0].get('referenceItem')
    # player = session['user_object']["userInfo"]["player"]
    # world = session['user_object']["userInfo"]["world"]

    # QuestDetailsPopup.buyTask and the other buyTask popups take this cost (getDynamicSkipCost) from the cash
    # before they send TBuyQuestTask(name, taskIndex, cost)
    session['user_object']["userInfo"]["player"]["cash"] -= max(0, int(param.get("cost") or 0))
    meta = {"newPVE": 0}
    handle_quest_progress(meta, progress_quest_task(param["name"], param["taskIndex"]))
    buy_quest_task_response = {"errorType": 0, "userId": 1, "metadata": meta, "data": []}
    return buy_quest_task_response


def expansion_scalar(scalar, n):
    """ExpansionItem.getAmount multiplies one by one (1 * s * s ...), which differs from s ** n in the last bit."""
    result = 1.0
    for _ in range(n):
        result *= scalar
    return result


def pay_expansion(code):
    """GMExpansion.buyExpansion -> Player.buyItem(item, useCash, 1). Coin expansion: resourceCosts (coins) and itemCosts
    (xk01), each GameItem.resourceCosts / itemCosts = int(ExpansionItem.getAmount(cost, scalar)), getAmount =
    cost * scalar^n, n = expansions.numBitsSet() - number of startingExpansionIndexes (counted before the new bit is
    set). Cash expansion: player.cash -= item.cash. Not modelled (not verified): ItemCostOverridesManager, WorldUpgrade
    getModifiedCost, DecorationsManager.applyResourceDiscount, the price-curve experiment, buy xp."""
    item = lookup_item_by_code(code)
    settings = game_settings['settings']['gamesettings']
    player = session['user_object']["userInfo"]["player"]
    n = sum(bin(word).count("1") for word in player["expansions"]["data"]) - \
        len(settings['-startingExpansionIndexes'].split(","))
    cost = item.get("cost") or {}
    if item.get("expansionType") == "cash":
        player['cash'] -= int(cost.get('-cash', 0))
        return
    resource_scalar = expansion_scalar(float(settings.get('-expansionResourceScalar', 1.5)), n)
    do_costs({k: str(int(int(v) * resource_scalar)) for k, v in cost.items() if k != '-cash'})
    item_scalar = expansion_scalar(float(settings.get('-expansionItemScalar', 1.5)), n)
    inventory = player["inventory"]["items"]
    for key, v in (item.get("itemcost") or {}).items():
        need = int(int(v) * item_scalar)
        if inventory.get(key[1:], 0) >= need:  # Player.removeInventoryItem takes nothing if there are too few
            inventory[key[1:]] = inventory.get(key[1:], 0) - need


def buy_expansion_response(param):
    print(repr(param))
    pay_expansion(param['code'])
    unlock_expansion(param['index'])
    meta = {"newPVE": 0}
    handle_quest_progress(meta, progress_action("expansionsPurchased"))
    buy_expansion_response = {"errorType": 0, "userId": 1, "metadata": meta,
                      "data": []}
    return buy_expansion_response


def purchase_contact_unlock(param):
    print(repr(param))
    item = lookup_item_by_code(param["itemCode"])

    #TODO specops contractMultiple
    unlock_cost = int(game_settings['settings']['gamesettings']['-contractUnlockMultiple']) * get_cash_cost(item, 1)

    player = session['user_object']["userInfo"]["player"]
    player['cash'] -= unlock_cost
    item_inventory = session['user_object']["userInfo"]["player"]["inventory"]["items"]
    item_inventory[param["itemCode"]] = item_inventory.get(param["itemCode"], 0) + 1
    if param["itemCode"] not in player['unlockedContracts']:  # Player.unlockContract: pushed only if not there yet
        player['unlockedContracts'].append(param["itemCode"])

    meta = {"newPVE": 0}
    purchase_contact_unlock = {"errorType": 0, "userId": 1, "metadata": meta,
                              "data": []}
    return purchase_contact_unlock


def speedup_cost(world_object, client_elapsed=None):
    """SpeedupScreen: the speedup item is the speedUp code (SP1..SP4) of the state machine's reference item (the
    research or contract that runs in the building); without one it is new SpeedupItem(null), priced by the time
    left from the <speedups> table. With a speedup item SpeedupItem.cash: with f = elapsedTime /
    actionDuration of the current state (ServerTimeProgressionHelper), ceil(cash) below 0.25, ceil(cash * 0.75)
    below 0.5, ceil(cash * 0.5) below 0.75, ceil(cash * 0.25) below 1, else 0 (no price tests). The time in the state
    is counted here from the state's lastUpdated (ms), the client's elapsed (ms) only when there is none."""
    reference = lookup_reference_item(world_object) or {}
    item = lookup_item_by_name(world_object["itemName"])
    values = item['stateMachineValues']
    state_machine = lookup_state_machine(values['-stateMachineName'], values.get('define', []),
                                         reference.get('referenceValues', {}).get('define'))
    state = lookup_state(state_machine, world_object.get("state", 0), world_object, False)
    duration = modified_duration(world_object, state, parse_duration(state.get("-duration", "0"))) * 1000
    if not duration:
        return 0
    if world_object.get("lastUpdated"):
        elapsed = datetime.now().timestamp() * 1000 - world_object["lastUpdated"]
    else:
        elapsed = float(client_elapsed or 0)
    elapsed = max(0, elapsed)
    if not reference.get("-speedUp"):
        # new SpeedupItem(null): ceil(GameSettingsInit.getCashAmountFromDurationMilliseconds(duration - elapsed)),
        # the cash of the <speedups> row with minDuration <= time left < maxDuration, 0 if none
        left = max(0, duration - elapsed)
        for row in simple_list(game_settings['settings']['speedups']['speedup']):
            if parse_duration(row['-minDuration']) * 1000 <= left < parse_duration(row['-maxDuration']) * 1000:
                return math.ceil(int(row['-cash']))
        return 0
    cash = int((lookup_item_by_code(reference["-speedUp"]).get("cost") or {}).get("-cash", 0) or 0)
    f = elapsed / duration
    for limit, share in ((0.25, 1), (0.5, 0.75), (0.75, 0.5), (1, 0.25)):
        if f < limit:
            return math.ceil(cash * share)
    return 0


def sell_price(item):
    """GameItem.sellPrice: floor(cost coins * sellBackRatio) for an item that costs coins, else
    floor(cash * cashCoinsBackRatio) for one that costs cash (GameItem.cash = getModifiedCash(1)), else 0; always
    paid in coins."""
    gamesettings = game_settings['settings']['gamesettings']
    coins = int(str((item.get("cost") or {}).get("-coins", 0) or 0).split("|")[0])
    if coins > 0:
        return math.floor(coins * float(gamesettings['-sellBackRatio']))
    cash = get_cash_cost(item, 1) if (item.get("cost") or {}).get("-cash") else 0
    if cash > 0:
        return math.floor(cash * float(gamesettings['-cashCoinsBackRatio']))
    return 0


def get_cash_cost(item, amount):
    #TODO unit price expirements cost
    #TODO priceTestSettings
    #TODO EXPERIMENT_LE_DISCOUNT_SALE
    cash_cost = float(item["cost"]["-cash"])

    required_level = int(item.get("requiredLevel", "0"))
    player_level = session["user_object"]["userInfo"]["player"]["level"]

    le_discount = 0
    if "requiredDate" in item:
        if required_level >= 25:
            if player_level >= 51:
                le_discount = .25
            elif player_level >= 35:
                le_discount = .15
        elif required_level >= 15:
            if player_level >= 51:
                le_discount = .30
            elif player_level >= 35:
                le_discount = .20
            elif player_level >= 20:
                le_discount = .10

    return math.ceil(cash_cost * amount * (1 - le_discount))


def select_response(param):
    meta = {"newPVE": 0}
    handle_quest_progress(meta, all_lambda(progress_action("select"),
                                           progress_parameter_equals("_item", param['itemCode'])))
    select_response = {"errorType": 0, "userId": 1, "metadata": meta,
                          "data": []}
    return select_response


def part_request_response(params):
    item = lookup_item_by_name(params[0])
    item_inventory = session['user_object']["userInfo"]["player"]["inventory"]["items"]

    item_inventory[item["-code"]] = item_inventory.get(item["-code"], 0) + len(params[3])

    meta = {"newPVE": 0}
    handle_quest_progress(meta, progress_gifted_parts(item, len(params[3])))
    handle_quest_progress(meta, progress_inventory_count())

    part_request_response = {"errorType": 0, "userId": 1, "metadata": meta,
                      "data": []}
    return part_request_response

def crew_request_response(params):
    # 'params': [[124], 10003, 'Parliament', 'crew']
    friends = params[0]
    building_id = params[1]
    building_name = params[2]
    action = params[3]
    
    building = lookup_object(building_id)
    
    if action == 'crew':
        
        current_crew = building.get("crewInfo", [])

        crewTemplate = lookup_crew_template(building_name)
        max_buyable_slots = int(crewTemplate.get("-numUnbuyableSlots", 0))  # the neighborhood template has none
        num_slots = len(crewTemplate["position"])

        # Empty slots are automatically filled.
        # big ids come as doubles (2681928178598866.0); other local saves are not in allies, they are always neighbors
        friends = [int(f) if isinstance(f, float) and f.is_integer() else f for f in friends]
        auto_accept_friends = [f for f in friends if allies.get(str(f), {"neighbor": True}).get("neighbor")]  # only neighbor allies can be added
        avail_slots = max(min(num_slots - len(current_crew), num_slots), 0)
        new_crew = current_crew + auto_accept_friends[:avail_slots]
        building["crewInfo"] = [str(x) for x in new_crew] # string needed, so that no friend is 'deleted' on display
        
        print(building_name, "new crew (max", num_slots, "slots):", building.get("crewInfo", []))
    
    meta = {"newPVE": 0}
    crew_request_response = {"errorType": 0, "userId": 1, "metadata": meta, 'data': []}
    return crew_request_response


def exit_battle_response():
    exit_battle_response = {"errorType": 0, "userId": 1, "metadata": {"newPVE": 0},
                      "data": []}

    #session["last_battle"] = session["battle"]
    session["battle"] = None

    return exit_battle_response


DEFAULT_CONTINUE_COST = 5  # SurvivalModeManager.DEFAULT_CONTINUE_COST
SURVIVAL_CONTINUE_COST_EXPERIMENT = "empire_survivalMode_continue_cost"  # SurvivalModeManager.EXPERIMENT_SURVIVALMODE_CONTINUE_COST


def survival_continue_cost():
    """SurvivalModeManager.continuePurchaseCost: <gamesettings SurvivalModeContinueCost="5,5,5,3,8,..."> split at
    "," and indexed by the variant of the experiment (the server never sends it, so variant 0, which is also what
    ExperimentsManager.getExperimentVariant gives for an experiment that is not there), DEFAULT_CONTINUE_COST when the
    list is shorter. The same price for every continue: nothing counts them."""
    variant = int(session['user_object'].get("experiments", {}).get(SURVIVAL_CONTINUE_COST_EXPERIMENT, 0) or 0)
    costs = str(game_settings['settings']['gamesettings'].get('-SurvivalModeContinueCost', "")).split(",")
    return int(costs[variant]) if variant < len(costs) else DEFAULT_CONTINUE_COST


def load_survival_mode_response(param):
    if param.get("continueGame"):
        # GMBattle.continueSurvivalBattle: the client takes the price from player.cash (canBuyCash checked before)
        # and then asks with continueGame; without this a reload gave the cash back.
        player = session['user_object']["userInfo"]["player"]
        player["cash"] = max(0, player["cash"] - survival_continue_cost())
    wave_index = session["fleets"]["FleetName"]["playerLevel"] + 1 if is_continued_survival(param) else 1
    if param.get("continueGame") or "playerFleet" in param or (not is_new_wave_survival(param) and is_resume_survival()):
        wave_index = wave_index - 1
    wave = lookup_wave("set3", wave_index)

    if "playerFleet" not in param and not is_new_wave_survival(param) and is_resume_survival():
        unit_codes = decode_unit_count_list(wave['fleet'])
        #baddies = [encode_unit_string(code, hp=hp) for code, hp in zip(unit_codes, session["battle"][1]) if hp > 0]
        baddies = encode_unit_strings(decode_unit_count_list(wave['fleet']))
    else:
        baddies = encode_unit_strings(decode_unit_count_list(wave['fleet']))

    fleet = {
        "type": wave["-unitType"],
        "uid": 1,
        "name": "FleetName",
        "status": 4096, #survival enemy
        "target": "",
        "consumables": [],
        "inventory": [],
        "playerLevel": wave_index,
        "specialBits": None,
        "lost": None,
        "lastUnitLost": None,
        "lastIndexLost": None,
        "allies": None,
        "battleTarget": None,
        "battleTimestamp": None,
        "ransomRandom": None,
        "ransomResource": None,
        "ransomAmount": None,
        "units": baddies,
        "store": [0],  # [0, 0, 0],
        "fleets": [],
        "upgrades": None,
        "hp": None,
        "invader": True
    }

    if "playerFleet" in param:
        load_survival_mode_resp = {"errorType": 0, "userId": 1, "metadata": {"newPVE": 0},
                                   "data": {'state': 1, 'storage': {"curSet": "set3", "curWave": wave_index, "curLoop": 0,
                                                                    "curPlayerFleet": None,
                                                                    "curEnemyFleet": None, "lastPlayedTime": 0,
                                                                    "rewardRefreshCount": 0, "rewards": {},
                                                                    "rewardChanged": False}}}
        session["fleets"][param['playerFleetName']] = param["playerFleet"]["units"]
    elif is_new_wave_survival(param):
        # load_survival_mode_resp = {"errorType": 0, "userId": 1, "metadata": {"newPVE": 0},
        #                            "data": {}}
        load_survival_mode_resp = {"errorType": 0, "userId": 1, "metadata": {"newPVE": 0},
                                   "data": {'state': 3, 'storage': {"curSet": "set3", "curWave": wave_index, "curLoop": 0,
                                                                    "curPlayerFleet": get_survival_player_fleet(),
                                                                    "curEnemyFleet": fleet, "lastPlayedTime": 0,
                                                                    "rewardRefreshCount": 0, "rewards": {},
                                                                    "rewardChanged": False}, "enemyWaveFleet": fleet, "playerFleet":get_survival_player_fleet()}}
        session["battle"] = session["last_battle"]
        session["battle"] = ([e for e in session["battle"][0] if e != 0], None, session["battle"][2], session["battle"][3])
        register_fleetname_fleet(fleet)
    elif is_resume_survival():
        print("resume paused survival")
        # load_survival_mode_resp = {"errorType": 0, "userId": 1, "metadata": {"newPVE": 0},
        #                            "data": {}}
        load_survival_mode_resp = {"errorType": 0, "userId": 1, "metadata": {"newPVE": 0},
                                   "data": {'state': 3,
                                            'storage': {"curSet": "set3", "curWave": wave_index, "curLoop": 0,
                                                        "curPlayerFleet": get_survival_player_fleet(),
                                                        "curEnemyFleet": fleet, "lastPlayedTime": 0,
                                                        "rewardRefreshCount": 0, "rewards": {},
                                                        "rewardChanged": False}, "enemyWaveFleet": fleet,
                                            "playerFleet": get_survival_player_fleet()}}
        #session["battle"] = session["last_battle"]  # paused # current battle is still in battle  WorldService.exitBattle isn't called on pause only genericString with ExitBattle
        # session["battle"] = ([e for e in session["battle"][0] if e != 0], None, session["battle"][2])
        register_fleetname_fleet(fleet)
    else:
        load_survival_mode_resp = {"errorType": 0, "userId": 1, "metadata": {"newPVE": 0},
                                   "data": {'state': 2, 'storage': {"curSet": "set3", "curWave": wave_index, "curLoop": 0,
                                                                    "curPlayerFleet": None,
                                                                    "curEnemyFleet": None, "lastPlayedTime": 0,
                                                                    "rewardRefreshCount": 0, "rewards": {},
                                                                    "rewardChanged": False}, "enemyWaveFleet": fleet}}
        register_fleetname_fleet(fleet)
        session["last_battle"] = None
    return load_survival_mode_resp


def is_continued_survival(param):
    return "FleetName" in session["fleets"] and \
           session["fleets"]["FleetName"]["status"] == 4096 and \
           (param["set"] is None or is_resume_survival())


def is_new_wave_survival(param):
    return param["set"] is None and not param.get("continueGame")


def is_resume_survival():
    return session.get("last_battle") and "FleetName" in session["fleets"] and session["fleets"]["FleetName"][
        "status"] == 4096


# def unit_encode


def unit_unlock_response(unit_code):
    """Unit research finished with parts (UnitPartsGather): the client adds the unit to player.unlockedUnits."""
    unlocked = session['user_object']["userInfo"]["player"].setdefault("unlockedUnits", [])
    if unit_code not in unlocked:
        unlocked.append(unit_code)
    return dummy_response()


def purchase_unlock_response(param):
    """Unlocking a market item: the client adds its code to player.unlockedItems and pays its unlockCost in cash."""
    try:
        item = lookup_item_by_code(param["itemCode"])
    except ValueError:
        item = None
    player = session['user_object']["userInfo"]["player"]
    unlocked = player.setdefault("unlockedItems", [])
    if item is None or param["itemCode"] in unlocked:
        return dummy_response()
    unlocked.append(param["itemCode"])
    try:
        cost = int(item.get("unlockCost", item.get("-unlockCost", 0)))
    except (TypeError, ValueError):
        cost = 0
    if cost > 0:  # without an own cost the client asks EarlyUnitUnlockManager, which the server does not know
        player["cash"] -= cost
    return dummy_response()


def unlock_resource_response(resource_type, multiplier):
    """Super ore mine: the client raises unlockedResource[type] to the new multiplier, never lowers it."""
    unlocked = session['user_object'].setdefault("unlockedResource", {})
    if int(multiplier) > int(unlocked.get(resource_type) or 0):
        unlocked[resource_type] = int(multiplier)
    return dummy_response()


def upgrade_research_building_response(building_type):
    """Research building upgrade: the client remembers the type in research2.buildingTypesUpgraded."""
    research2 = session['user_object']["userInfo"]["world"].setdefault("research2", {})
    upgraded = research2.get("buildingTypesUpgraded") or []
    if building_type not in upgraded:
        upgraded.append(building_type)
    research2["buildingTypesUpgraded"] = upgraded
    return dummy_response()


def _param(obj, key, default=None):
    """AMF parameters arrive as dicts or as typed objects."""
    return obj.get(key, default) if isinstance(obj, dict) else getattr(obj, key, default)


def _response(meta=None):
    return {"errorType": 0, "userId": 1, "metadata": meta or {"newPVE": 0}, "data": []}


def buy_full_heal_response(param):
    """Combat bar full heal: the client pays the heal price in cash (the heal item itself comes via buyItem)."""
    session['user_object']["userInfo"]["player"]["cash"] -= int(_param(param, "cost", 0) or 0)
    return _response()


def multi_harvest_response(params):
    """Harvest several objects at once: the client pays the discounted energy once and then sends a setState per
    object, for which the server charges each object's full energy. Give back the discount."""
    cost, discounted_cost = int(params[3] or 0), int(params[4] or 0)
    refund = cost - discounted_cost
    if refund > 0:
        session['user_object']["userInfo"]["player"]["energy"] += refund
        session['user_object']["userInfo"]["world"]["resources"]["energy"] += refund
    return _response()


def buy_reward_item_response(param):
    """Buying a quest or mini series reward: one item to the inventory, paid with its cash price."""
    code = _param(param, "code")
    try:
        item = lookup_item_by_code(code)
    except ValueError:
        return _response()
    player = session['user_object']["userInfo"]["player"]
    player["cash"] -= int((item.get("cost") or {}).get("-cash", 0) or 0)
    inventory = player["inventory"]["items"]
    inventory[code] = inventory.get(code, 0) + 1
    return _response()


def spend_response(param):
    """Paying for a quest task ("spend" button): take the resource or item and complete the matching spend task."""
    spend_type, code, amount = _param(param, "type"), _param(param, "code"), int(_param(param, "amount", 0) or 0)
    if spend_type == "item":
        inventory = session['user_object']["userInfo"]["player"]["inventory"]["items"]
        inventory[code] = inventory.get(code, 0) - amount
        if inventory[code] <= 0:
            del inventory[code]
    else:
        do_costs({"-" + spend_type: str(amount)})

    def complete_task(task, progress, i, extra, *args):
        extra["total"] = int(task["_total"])
        return True

    meta = {"newPVE": 0}
    handle_quest_progress(meta, all_lambda(progress_action("spend"), progress_parameter_equals("_type", spend_type),
                                           progress_parameter_implies("_item", code), complete_task))
    return _response(meta)


def buy_quest_restart_task_response(param):
    """Restarting an expired timed quest for cash."""
    name = _param(param, "name")
    quest = lookup_quest(name)
    if quest is None:
        return _response()
    session['user_object']["userInfo"]["player"]["cash"] -= int(quest.get("_restartCost", 0) or 0)
    for session_quest in session['quests']:
        if session_quest["name"] == name:
            session_quest["expired"] = False
    return _response()


def upgrade_state_response(params):
    """Parliament upgrade from matchmaking: the client switches the building to the given state."""
    object_id = _param(params[0], "id")
    try:
        game_object = lookup_object(object_id)
    except ValueError:
        return _response()
    game_object["state"] = params[2]
    game_object["lastUpdated"] = datetime.now().timestamp() * 1000
    return _response()


def remove_expired_inventory_response(param):
    """Items whose date has passed are taken out of the inventory by the client, one at a time."""
    code = _param(param, "code")
    inventory = session['user_object']["userInfo"]["player"]["inventory"]["items"]
    if code in inventory:
        inventory[code] -= 1
        if inventory[code] <= 0:
            del inventory[code]
    return _response()


def dummy_response():
    dummy_response = {"errorType": 0, "userId": 1, "metadata": {"newPVE": 0},
                      "data": []}
    return dummy_response


def no_data_response():
    """An answer the client leaves alone: Transaction.onAmfComplete only calls the transaction's onComplete when data
    is not null. TResolveBattle.onComplete would read [] as a battle result that is out of sync and fail."""
    return {"errorType": 0, "userId": 1, "metadata": {"newPVE": 0}, "data": None}


@app.route("/language_editor")
def language_editor():
    tree = ET.parse("assets/29oct2012/en_US.xml")
    root = tree.getroot()
    for pkg in root:
        print(pkg.tag, pkg.attrib)
        for text in pkg:
            print("  ",text.tag, text.attrib)

    return '', 204



# @app.after_request
# def add_header(r):
#     """
#     Add headers to both force latest IE rendering engine or Chrome Frame,
#     and also to cache the rendered page for 10 minutes.
#     """
#     # r.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
#     # r.headers["Pragma"] = "no-cache"
#     # r.headers["Expires"] = "0"
#     # r.headers['Cache-Control'] = 'public, max-age=0'
#     return r

@socketio.on('message')
def handle_message(message):
    print('received message: ' + message)


@socketio.on('my event')
def handle_my_custom_event(json):
    print('received json: ' + str(json))


@socketio.on('delete_save')
def delete_save(message):
    # session.permanent = False
    # session.clear() #unsolved flask-session bug

    # print('deleted save: ' + message)
    print("Save will be deleted after redirect " + message)


@app.errorhandler(500)
def server_error_page(error):
    global crash_log_editor
    # in its own thread: the editor waits until it is closed, the answer must not. One editor at a time: the client
    # sends a failed batch again and again
    if settings.crash_log and not (crash_log_editor and crash_log_editor.is_alive()):
        crash_log_editor = threading.Thread(target=editor.edit, kwargs={"filename": os.path.join(log_path(), "log.txt")},
                                            daemon=True)
        crash_log_editor.start()
    return 'It went wrong'


crash_log_editor = None


def enc_hook(obj):
    if isinstance(obj, BattleContext):
        return {
            "__type__": "BattleContext",
            "__v__": 1,
            "map_name": obj.map_name,
            "island": obj.island,
            "replaying": obj.replaying,
        }
    if obj is pyamf.Undefined:  # what the client sends can end up in the save game
        return None
    if isinstance(obj, pyamf.amf3.ByteArray):
        return obj.getvalue()
    raise TypeError

def decode_objects(obj):
    if isinstance(obj, dict) and (obj.get("__type__") == "BattleContext" or obj.get("type") == "BattleContext"): #something odd going on
        return BattleContext(
            map_name=obj.get("map_name"),
            island=obj.get("island"),
            replaying=obj.get("replaying", False),
        )

    if isinstance(obj, list):
        return [decode_objects(x) for x in obj]

    if isinstance(obj, dict):
        return {k: decode_objects(v) for k, v in obj.items()}

    return obj

_original_init = MsgSpecSerializer.__init__

def serializer_init_patch(self, app, format):
    _original_init(self, app, format)

    self.encoder = msgspec.msgpack.Encoder(enc_hook=enc_hook)
    original_decode = self.decode

    def decode_wrapper(data):
        return decode_objects(original_decode(data))

    self.decode = decode_wrapper

MsgSpecSerializer.__init__ = serializer_init_patch


def configure_app(app):
    """Sets the app up the way the server runs it, before it serves (the tests set it up with this too): the crash
    log, compression, the log page's Socket.IO, the host check around everything, the save games in the database and
    the save lock, and the pickled saves converted."""
    set_crash_log(settings.crash_log)
    if settings.compression:
        compress.init_app(app)
    socketio.init_app(app)
    app.wsgi_app = KnownHostsOnly(app.wsgi_app)  # around Flask-SocketIO's middleware, so Socket.IO is checked too
    db.init_app(app)
    sess.init_app(app)
    app.session_interface = AssetSkippingSessionInterface(app.session_interface)
    with app.app_context():
        convert_pickled_saves()


if __name__ == '__main__':
    if 'WERKZEUG_RUN_MAIN' not in os.environ and settings.open_browser:
        if os.path.exists(os.path.join("chromium", "chrome.exe")):
            threading.Timer(1.25, lambda: os.system(os.path.join("chromium", "chrome.exe") + " --user-data-dir=\"" + os.path.join(my_games_path(), "chromium-profile") + "\"" + " --allow-outdated-plugins " + ("--app=" if settings.app_mode else "") + "http://" + settings.http_host + ":" + str(settings.port) + "/" + settings.http_path)).start()
        elif os.path.exists(os.path.join("chromium", "chrome")):
            threading.Timer(1.25, lambda: os.system(os.path.join("chromium", "chrome") + " --user-data-dir=\"" + os.path.join(my_games_path(), "chromium-profile") + "\"" + " --–allow-outdated-plugins " + ("--app=" if settings.app_mode else "") + "http://" + settings.http_host + ":" + str(settings.port) + "/" + settings.http_path)).start()
        else:
            threading.Timer(1.25, lambda: webbrowser.open("http://" + settings.http_host + ":" + str(settings.port) + "/" + settings.http_path)).start()
    # init_db(app, db)
    configure_app(app)
    # session.app.session_interface.db.create_all()
    # app.session_interface.db.create_all()
    # db.create_all()

    socketio.run(app, host=settings.host, port=settings.port, debug=settings.debug, allow_unsafe_werkzeug=True)
    # app.run(host='127.0.0.1', port=5005, debug=True)
    # logging.getLogger('socketio').setLevel(logging.ERROR)
    # logging.getLogger('engineio').setLevel(logging.ERROR)
    # logging.getLogger('geventwebsocket.handler').setLevel(logging.ERROR)