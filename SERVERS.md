## Support for servers
### Setting up a server

:file_cabinet:  You can download the binary compiled version: [installer](../../releases/latest) <br>
and run the executable:
```
empires-server.exe --host <host_IP> --port <port_number>
```
:file_cabinet:  Or you can clone the latest version:
 ```bash
 git clone https://github.com/AcidCaos/raisetheempires
 cd raisetheempires
 pip install -r requirements.txt
 ```
and run the server:
```
python empires-server.py --host <host_IP> --port <port_number>
```

:keyboard: Configure the server by **Command line arguments** when running the executable:

| Synopsis                  | Description                                                    | Notes                                      |
|---------------------------|----------------------------------------------------------------|--------------------------------------------|
|``--port <port_number>``   | Sets the server's running port number                          | Default: `port_number = 5005`<br /> Recommended: `port_number > 1024`           |
|``--host <host_IP>``       | Sets the host to listen on `0.0.0.0` for all <br />interfaces. There is no login: anyone who can reach the server can read, change and delete every save, so only use it on a network you trust. Use the server's IP address in the browser, host names other than localhost are refused   | Default: `host_IP = 127.0.0.1`<br /> `<host_IP> = 127.0.0.1` for only localhost |
|``--http-host <host_IP>``  | Opened address to the Web Browser on <br />startup              | Default: `host_IP = 127.0.0.1`<br /> `<host_IP>` should not be `0.0.0.0`        |
|``--no-popup``             | The game page is not opened in the Web <br />Browser on startup | Default: the page is opened on startup     |
|``--http-path <page_path>``| Sets a specific page to open on startup                        | Default: `page_path = ''`                  |
|``--debug``                | Sets debugging option to `true`                                | Default: debugging option disabled<br /> Not recommended for servers |
|``--no-crash-log``         | Disables crash log popups                                      | Default: notepads are opened on error<br /> Recommended for servers |
|``--no-compression``       | Disables compression                                           | Default: compression is used<br /> Not recommended for servers |
|``--no-caching``           | Disables caching of modded files                               | Default: caching is used<br /> Not recommended for servers |
|``--no-app_mode``          | Disables app mode in chromium and hides UI elements            | Default: app mode is used<br /> App mode prevents using outdated browsers for other purposes|
|``--mayhem``               | Turns on the Raven Mayhem attack on the Parliament (`mayhem.py`) | Default: off<br /> Not tried in game yet |
|``--worldgames``           | Turns on the World Games: stadium, 17 daily quests, gold medals for gold units (`world_games.py`) | Default: off<br /> Not tried in game yet |
|``--lefactory``            | Turns on the Limited Edition Unit Factory: four units a week built from parts (`le_factory.py`); the weekly catalog is our own rule, not the original data | Default: off<br /> Not tried in game yet |
|``--defensetower``         | Turns on the Defense Tower: quests that give towers 1 and 2, the 8 hour timer run with energy drinks (`defense_tower.py`) | Default: off<br /> Not tried in game yet |
|``--neighborhood``         | Turns on the Neighborhood: houses moved into a building with 3 blocks, harvested together with a coin bonus for full blocks (`neighborhood.py`); blocks 2 and 3 need `PU_NeighborhoodParts.swf`, which is not in the assets: another building's parts window is served in its place | Default: off<br /> Not tried in game yet |
|``--warehouses``           | Turns on the unit Warehouses (air, navy, army depots): store units, take them out, upgrade the tiers with parts (`warehouses.py`) | Default: off<br /> Not tried in game yet |
|``--botraids``             | Turns on the bot raids: while the player is away a bot empire occupies a part of the island (`bot_raids.py`); `hours = N` under `[Raids]` in `RaiseTheEmpires.ini` sets the least time between two raids (at least 1) | Default: off, 4 hours |


:fax: Setup your router and firewall configuration

:speech_balloon: If you are having any issues, contact us on [Discord](https://discord.gg/xrNE6Hg)
