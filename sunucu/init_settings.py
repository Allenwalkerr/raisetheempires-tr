import configparser
import getopt
import sys


debug = False
host = '127.0.0.1'  # host to listen on 0.0.0.0 for all interfaces, 127.0.0.1 for only localhost
http_host = '127.0.0.1'  # host to open on the webbrowser, can't be 0.0.0.0
http_path = ''  # in order to open a specific page on startup
port = 5005
open_browser = True
crash_log = True
compression = True
caching = True
app_mode = True
mayhem = False  # Raven Mayhem on the Parliament (mayhem.py): not tried in the game yet, so --mayhem turns it on
worldgames = False  # World Games (world_games.py): not tried in the game yet, so --worldgames turns it on
lefactory = False  # Limited Edition Unit Factory (le_factory.py): not tried in the game yet, so --lefactory turns it on
defensetower = False  # Defense Tower (defense_tower.py): not tried in the game yet, so --defensetower turns it on
botraids = False  # bot empires raid the island (bot_raids.py); --botraids turns it on
raid_hours = None  # hours between two raids, RaiseTheEmpires.ini [Raids] hours; None: the game's own 4 hours
leaderboards = True  # the leaderboards of the trophy button (leaderboards.py); --no-leaderboards turns them off
warehouses = False  # unit Warehouses / depots (warehouses.py): not tried in the game yet, so --warehouses turns it on
neighborhood = False  # Neighborhood (neighborhood.py): not tried in the game yet, so --neighborhood turns it on

# the features that are off by default; each can be turned on with --name or in RaiseTheEmpires.ini [Features]
FEATURES = ("mayhem", "worldgames", "lefactory", "defensetower", "neighborhood", "warehouses", "botraids")


def read_features(ini_path="RaiseTheEmpires.ini"):
    """[Features] of RaiseTheEmpires.ini (read from the working folder, as save_engine reads it): name = true turns a
    feature on, so the installed empires-server.exe, which is started without options, can use them too."""
    config = configparser.ConfigParser()
    try:
        config.read(ini_path, encoding="utf-8")
    except (configparser.Error, UnicodeDecodeError) as e:
        print("Error: cannot read", ini_path, e)
        return
    if config.has_option("Raids", "hours"):
        global raid_hours
        try:
            raid_hours = config["Raids"].getfloat("hours")
            if not 0 < raid_hours < float("inf"):
                raise ValueError
        except (ValueError, configparser.Error):
            raid_hours = None
            print("Error: [Raids] hours must be a number")
    if "Features" not in config:
        return
    for name in FEATURES:
        try:
            if config["Features"].getboolean(name, fallback=False):
                globals()[name] = True
                print("Feature on (RaiseTheEmpires.ini):", name)
        except ValueError:
            print("Error: [Features]", name, "must be true or false")


def read_ops():
    read_features()
    global host, port, http_host, http_path, debug, open_browser, crash_log, compression, caching, app_mode, mayhem, worldgames, lefactory, defensetower, neighborhood, warehouses, leaderboards, botraids
    try:
        opts, args = getopt.getopt(sys.argv[1:], "", ["debug", "host=", "port=", "http-host=", "http-path=", "no-popup", "no-crash-log", "no-compression", "no-caching", "no-app_mode", "mayhem", "worldgames", "lefactory", "defensetower", "neighborhood", "warehouses", "no-leaderboards", "botraids"])
    except getopt.GetoptError as e:
        print("Error:", e.msg)
        exit(1)

    for o, a in opts:
        if o == '--host':
            host = a
        elif o == '--port':
            port = int(a)
        elif o == '--http-host':
            http_host = a
        elif o == '--http-path':
            http_path = a
        elif o == '--debug':
            debug = True
        elif o == '--no-popup':
            open_browser = False
        elif o == '--no-crash-log':
            crash_log = False
        elif o == '--no-compression':
            compression = False
        elif o == '--no-caching':
            caching = False
        elif o == '--no-app_mode':
            app_mode = False
        elif o == '--mayhem':
            mayhem = True
        elif o == '--worldgames':
            worldgames = True
        elif o == '--lefactory':
            lefactory = True
        elif o == '--defensetower':
            defensetower = True
        elif o == '--neighborhood':
            neighborhood = True
        elif o == '--warehouses':
            warehouses = True
        elif o == '--botraids':
            botraids = True
        elif o == '--no-leaderboards':
            leaderboards = False
