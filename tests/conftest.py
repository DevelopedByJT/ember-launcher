"""Tests run against a pretend home folder, never your real one."""

import json
import os
import sqlite3
import tempfile
from pathlib import Path

HOME = Path(tempfile.mkdtemp(prefix="ember-test-"))
os.environ["HOME"] = str(HOME)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
for name in ("XDG_CONFIG_HOME", "XDG_DATA_HOME"):
    os.environ.pop(name, None)


def write(path, text):
    path = HOME / path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def steam_game(app_id, name, flags=4):
    write(f".steam/steam/steamapps/appmanifest_{app_id}.acf",
          f'"AppState"\n{{\n"appid" "{app_id}"\n"name" "{name}"\n"StateFlags" "{flags}"\n'
          f'"installdir" "../../../etc"\n"SizeOnDisk" "5000000000"\n}}')


steam_game("620", "Portal 2")
steam_game("70", "Half Finished", flags=1026)
steam_game("1493710", "Proton Experimental")
steam_game("1; rm -rf ~", "Tampered")
heroic = ".var/app/com.heroicgameslauncher.hgl/config/heroic/"
write(heroic + "legendaryConfig/legendary/installed.json", json.dumps({
    "Fern": {"title": "Alan Wake", "install_size": 1000},
    "x&runner=evil": {"title": "Tampered"},
    "dlc": {"title": "Some DLC", "is_dlc": True},
}))
write(heroic + "gog_store/installed.json", json.dumps({"installed": [{"appName": "12345"}]}))
write(heroic + "store_cache/gog_library.json", json.dumps({"games": [{"app_name": "12345", "title": "Unreal"}]}))
write(heroic + "nile_config/nile/installed.json", "{damaged")
write(".config/xodus-nexus/shortcuts/launch-game", "#!/bin/sh\n")
write(".config/xodus-nexus/launcher-state.json", json.dumps({"games": [
    {"id": "0a1b", "title": "Forza", "installState": "ready"},
    {"id": "0a1c", "title": "Half Downloaded", "installState": "incomplete"},
    {"id": "0a; rm -rf ~", "title": "Tampered", "installState": "ready"}, "damaged", {"title": "No ID"}]}))
write(".var/app/net.lutris.Lutris/data/lutris/pga.db", "")
with sqlite3.connect(HOME / ".var/app/net.lutris.Lutris/data/lutris/pga.db") as database:
    database.execute("CREATE TABLE games (id INTEGER, name TEXT, installed INTEGER, lastplayed INTEGER, playtime REAL)")
    database.execute("INSERT INTO games VALUES (3, 'Battle.net', 1, 1700000000, 2.5), (4, 'Removed', 0, 0, 0)")
