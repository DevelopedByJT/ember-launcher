"""Finds the games in Steam, Heroic, Lutris and Nexus, your own Windows games, and older consoles' games.

Read-only: nothing here changes another launcher's files.
"""

import configparser
import hashlib
import json
import re
import sqlite3
import subprocess
import time
from calendar import timegm
from dataclasses import dataclass, field
from pathlib import Path

from ember.storage import (
    HOME,
    PLAYED,
    STEAM_LIBRARY,
    STORE_LIBRARY,
    WINDOWS_GAMES,
    read_json,
)

STEAM = HOME / ".steam/steam"
HEROIC = [
    HOME / ".var/app/com.heroicgameslauncher.hgl/config/heroic",
    HOME / ".config/heroic",
]
LUTRIS_DATABASES = [
    HOME / ".var/app/net.lutris.Lutris/data/lutris/pga.db",
    HOME / ".local/share/lutris/pga.db",
]
# Nexus was rewritten in December 2026, and keeps its files somewhere new. The newest place comes first.
NEXUS = [HOME / ".local/share/nexus/profile", HOME / ".local/share/nexus/rust-profiles/default/service", HOME / ".config/xodus-nexus"]
OLD_NEXUS = NEXUS[-1]

STORES = {
    "steam": "Steam",
    "epic": "Epic Games",
    "gog": "GOG",
    "amazon": "Amazon Games",
    "sideload": "Heroic",
    "lutris": "Lutris",
    "nexus": "Nexus",
    "windows": "Windows",
    "emulated": "Emulators",
}

# What a game's ID may look like in each store. Anything else is ignored, so a
# tampered file can't sneak extra instructions into a launch command.
_HEROIC_ID = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}")
_NUMBER = re.compile(r"[0-9]{1,10}")
ID_RULES = {
    "steam": _NUMBER,
    "lutris": _NUMBER,
    "nexus": re.compile(r"[0-9A-Za-z][0-9A-Za-z-]{0,127}", re.ASCII),
    **dict.fromkeys(("windows", "emulated"), re.compile(r"[0-9a-f]{12}")),
    **dict.fromkeys(("epic", "gog", "amazon", "sideload"), _HEROIC_ID),
}
STEAM_TOOLS = ("Proton", "Steam Linux Runtime", "Steamworks", "Wallpaper Engine")


@dataclass(frozen=True)
class Game:
    store: str
    id: str
    name: str
    installed: bool = True
    size: int = 0  # bytes
    last_played: int = 0  # seconds since 1970
    minutes: int = 0  # total playtime, where the store tells us
    folder: str = ""
    ours: bool = False  # Ember installs and runs it, not another launcher
    shared: bool = False  # Heroic installed it, and Ember runs it from the same folder
    console: str = ""  # which console it's from, if it's played with an emulator
    key: str = field(init=False)

    def __post_init__(self):
        if not ID_RULES[self.store].fullmatch(self.id):
            raise ValueError(f"Unexpected {self.store} game ID")
        if not self.name.strip():
            raise ValueError("Game has no name")
        object.__setattr__(self, "key", f"{self.store}-{self.id}")


def number(value):
    try:
        return max(0, int(float(value)))
    except (TypeError, ValueError, OverflowError):
        return 0


def collect(entries):
    """Build games, skipping any entry that fails the ID check."""
    for entry in entries:
        try:
            yield Game(**entry)
        except (ValueError, TypeError, AttributeError):
            continue


# ---------------------------------------------------------------- Steam
def _vdf(path):
    """Read the simple "key" "value" lines in Steam's own file format."""
    text = path.read_text(encoding="utf-8", errors="replace")
    pairs = re.findall(r'"([^"]+)"\s+"((?:[^"\\]|\\.)*)"', text)
    return [(key.lower(), re.sub(r"\\(.)", r"\1", value)) for key, value in pairs]


def _nested(text):
    """Steam's file format in full, as dictionaries inside dictionaries."""
    result, open_blocks, name = {}, [], None
    block = result
    for word, brace in re.findall(r'"((?:[^"\\]|\\.)*)"|([{}])', text):
        if brace == "{":
            open_blocks.append(block)
            block = block.setdefault(name, {}) if isinstance(block.get(name, {}), dict) else {}
            name = None
        elif brace:
            block = open_blocks.pop() if open_blocks else result
        elif name is None:
            name = word.lower()
        else:
            block[name], name = word, None
    return result


def steam_playtime():
    """Minutes and last played for each game, from Steam's own notes on this computer."""
    found = {}
    for path in (STEAM / "userdata").glob("*/config/localconfig.vdf"):
        block = _nested(path.read_text(encoding="utf-8", errors="replace"))
        for name in ("userlocalconfigstore", "software", "valve", "steam", "apps"):
            block = block.get(name) if isinstance(block, dict) else None
        for app_id, notes in (block or {}).items():
            if isinstance(notes, dict):
                old = found.get(app_id, (0, 0))
                new = (number(notes.get("playtime")), number(notes.get("lastplayed")))
                found[app_id] = tuple(map(max, old, new))
    return found


def steam_folders():
    folders = {STEAM / "steamapps"}
    index = STEAM / "steamapps/libraryfolders.vdf"
    if index.is_file():
        folders |= {Path(v) / "steamapps" for k, v in _vdf(index) if k == "path"}
    # The same folder can be listed twice through a link.
    return {folder.resolve() for folder in folders if folder.is_dir()}


def steam():
    games = {}
    for folder in steam_folders():
        for manifest in folder.glob("appmanifest_*.acf"):
            info = dict(reversed(_vdf(manifest)))  # keep the first of any repeats
            fully_installed = number(info.get("stateflags")) & 4
            name = info.get("name", "")
            if not fully_installed or name.startswith(STEAM_TOOLS):
                continue
            games[info.get("appid", "")] = dict(
                store="steam",
                id=info.get("appid", ""),
                name=name,
                size=number(info.get("sizeondisk")),
                last_played=number(info.get("lastplayed")),
                folder=str(folder / "common" / Path(info.get("installdir", "")).name),
            )
    for app_id, (minutes, last_played) in steam_playtime().items():
        if app_id in games:
            games[app_id] |= dict(minutes=minutes, last_played=max(last_played, games[app_id]["last_played"]))
    # Add games you own but haven't installed, if Steam is connected.
    for owned in read_json(STEAM_LIBRARY, list):
        app_id = str(owned.get("appid", ""))
        game = games.setdefault(
            app_id,
            dict(store="steam", id=app_id, name=owned.get("name", ""), installed=False),
        )
        game["minutes"] = max(game.get("minutes", 0), number(owned.get("playtime_forever")))
        game["last_played"] = game.get("last_played") or number(owned.get("rtime_last_played"))
    return games.values()


# ---------------------------------------------------------------- Heroic
def _heroic_titles(root, cache_name, list_name):
    listed = read_json(root / "store_cache" / cache_name).get(list_name, [])
    return {str(game.get("app_name")): game.get("title", "") for game in listed}


def heroic_times(root):
    """Heroic writes down minutes played, and when you last played."""
    for app_id, notes in read_json(root / "store/timestamp.json").items():
        if isinstance(notes, dict):
            try:
                last = timegm(time.strptime(str(notes.get("lastPlayed"))[:19], "%Y-%m-%dT%H:%M:%S"))
            except ValueError:
                last = 0
            yield app_id, dict(minutes=number(notes.get("totalPlayed")), last_played=last)


def heroic():
    for root in HEROIC:
        times = dict(heroic_times(root))
        for game in heroic_games(root):
            yield game | times.get(game["id"], {})


def heroic_games(root):
    if root.is_dir():
        epic = read_json(root / "legendaryConfig/legendary/installed.json")
        for app_id, info in epic.items():
            if not info.get("is_dlc"):
                yield dict(
                    store="epic",
                    id=app_id,
                    name=info.get("title", ""),
                    size=number(info.get("install_size")),
                    folder=info.get("install_path") or "",
                )

        titles = _heroic_titles(root, "gog_library.json", "games")
        for info in read_json(root / "gog_store/installed.json").get("installed", []):
            app_id = str(info.get("appName"))
            if not info.get("is_dlc"):
                yield dict(
                    store="gog",
                    id=app_id,
                    name=titles.get(app_id, ""),
                    folder=info.get("install_path") or "",
                )

        titles = _heroic_titles(root, "nile_library.json", "library")
        for info in read_json(root / "nile_config/nile/installed.json", list):
            app_id = str(info.get("id"))
            yield dict(
                store="amazon",
                id=app_id,
                name=titles.get(app_id, ""),
                size=number(info.get("size")),
                folder=info.get("path") or "",
            )

        for info in read_json(root / "sideload_apps/library.json").get("games", []):
            if info.get("is_installed"):
                yield dict(
                    store="sideload", id=str(info.get("app_name")), name=info.get("title", "")
                )


# ---------------------------------------------------------------- Lutris
def _lutris_database(path):
    # mode=ro: opened read-only, so Lutris' data can't be damaged.
    with sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True, timeout=3) as database:
        database.row_factory = sqlite3.Row
        for row in database.execute("SELECT * FROM games WHERE installed = 1"):
            row = dict(row)
            yield dict(
                store="lutris",
                id=str(row["id"]),
                name=row["name"],
                last_played=number(row.get("lastplayed")),
                minutes=number((row.get("playtime") or 0) * 60),
                folder=row.get("directory") or "",
            )


def lutris():
    database = next((path for path in LUTRIS_DATABASES if path.is_file()), None)
    if database:
        try:
            return list(_lutris_database(database))
        except (sqlite3.Error, KeyError, TypeError):
            pass  # layout changed: ask Lutris itself instead
    if not flatpak_installed("net.lutris.Lutris"):
        return []
    output = subprocess.run(
        ["flatpak", "run", "net.lutris.Lutris", "-lo", "--json"],
        capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL,
    ).stdout
    start = re.search(r"^\[", output, re.MULTILINE)
    if not start:
        return []
    games, _ = json.JSONDecoder().raw_decode(output[start.start():])
    return [dict(store="lutris", id=str(g["id"]), name=g["name"]) for g in games]


# ---------------------------------------------------------------- Nexus
def _desktop_entry(path):
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        parser.read(path, encoding="utf-8")
        return parser["Desktop Entry"]
    except (OSError, KeyError, UnicodeError, configparser.Error):
        return {}


def nexus_games():
    """Nexus' installed games: {id: (its Nexus' folder, name)}. A game in both kinds of Nexus is listed once, from the newer."""
    found, names = {}, set()
    for root in NEXUS:
        saved = read_json(root / "launcher-state.json").get("games")
        for game in saved if isinstance(saved, list) else ():
            if isinstance(game, dict) and game.get("installState") == "ready" and ID_RULES["nexus"].fullmatch(str(game.get("id"))):
                name = str(game.get("title") or "Nexus game")
                if game["id"] not in found and name.casefold() not in names:
                    found[game["id"]] = (root, name)
                    names.add(name.casefold())
    return found


def nexus():
    for game_id, (_root, name) in nexus_games().items():
        yield dict(store="nexus", id=game_id, name=name)


# ---------------------------------------------------------------- Your own Windows games
def slot(key):
    """The short name Ember files a store game's Windows folder, log and playtime under."""
    return hashlib.sha256(key.encode()).hexdigest()[:12]


def windows():
    """Games Ember runs itself: your own, and any it installed from Epic, GOG or Amazon."""
    owned = read_json(STORE_LIBRARY)
    for store in ("epic", "gog", "amazon"):
        for app, details in (owned.get(store) or {}).items():
            yield dict(store=store, id=app, name=details.get("name", ""), installed=False, ours=True)
    for game_id, record in read_json(WINDOWS_GAMES).items():
        played = read_json(PLAYED / f"windows-{game_id}.json")
        program = Path(record.get("exe") or "/")
        store, folder = record.get("store"), Path(record.get("path") or "/")
        if store:
            yield dict(
                store=store, id=record.get("app", ""), name=record.get("name", ""), ours=True,
                installed=len(folder.parts) > 1 and folder.is_dir(), size=number(record.get("size")),
                minutes=number(played.get("minutes")), last_played=number(played.get("last")), folder=str(folder),
                shared=bool(record.get("shared")),
            )
            continue
        yield dict(
            store="windows", id=game_id, name=record.get("name", ""), ours=True,
            installed=program.is_file(),
            minutes=number(played.get("minutes")), last_played=number(played.get("last")),
            folder=str(program.parent) if program.is_file() else record.get("folder", ""),
        )


# ---------------------------------------------------------------- Everything
def scan():
    """Find every game. One broken launcher never hides the others."""
    from ember import emulators  # here, because it needs this file first

    games, problems = [], []
    for label, finder in (("Steam", steam), ("Heroic", heroic), ("Lutris", lutris),
                          ("Nexus", nexus), ("Windows games", windows), ("Emulator games", emulators.games)):
        try:
            games += collect(finder())
        except Exception as error:
            problems.append(f"{label} couldn't be read ({type(error).__name__})")
    # The same Epic, GOG or Amazon game can turn up twice: in Heroic, and in Ember's own list.
    best = {}
    for game in games:
        old = best.get(game.key)
        if not old or (game.installed, game.ours, game.minutes) > (old.installed, old.ours, old.minutes):
            best[game.key] = game
    return list(best.values()), problems


def flatpak_installed(app_id):
    roots = (Path("/var/lib/flatpak"), HOME / ".local/share/flatpak")
    return any((root / "app" / app_id).is_dir() for root in roots)


def watched_folders():
    """Folders that change when a game is installed or removed."""
    folders = [*steam_folders(), *NEXUS]
    folders += [path.parent for path in LUTRIS_DATABASES]
    for root in HEROIC:
        folders += [root / "legendaryConfig/legendary", root / "gog_store", root / "nile_config/nile"]
    return [str(folder) for folder in folders if folder.is_dir()]
