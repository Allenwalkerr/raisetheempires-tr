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
warehouses = False  # unit Warehouses / depots (warehouses.py): not tried in the game yet, so --warehouses turns it on
neighborhood = False  # Neighborhood (neighborhood.py): not tried in the game yet, so --neighborhood turns it on

def read_ops():
    global host, port, http_host, http_path, debug, open_browser, crash_log, compression, caching, app_mode, mayhem, worldgames, lefactory, defensetower, neighborhood, warehouses
    try:
        opts, args = getopt.getopt(sys.argv[1:], "", ["debug", "host=", "port=", "http-host=", "http-path=", "no-popup", "no-crash-log", "no-compression", "no-caching", "no-app_mode", "mayhem", "worldgames", "lefactory", "defensetower", "neighborhood", "warehouses"])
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
