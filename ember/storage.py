"""Where Ember keeps its files, and how it reads and writes them safely."""

import json
import os
import tempfile
from pathlib import Path

HOME = Path.home()
PACKAGE = Path(__file__).resolve().parent


def _xdg(variable, default):
    """Use the standard Linux folder, ignoring odd (relative) values."""
    value = Path(os.environ.get(variable, ""))
    return (value if value.is_absolute() else HOME / default) / "ember-launcher"


CONFIG = _xdg("XDG_CONFIG_HOME", ".config")
DATA = _xdg("XDG_DATA_HOME", ".local/share")
SETTINGS = CONFIG / "settings.json"
HISTORY = DATA / "history.json"
INFO = DATA / "game-info.json"
STEAM_LIBRARY = DATA / "steam-library.json"
ART = DATA / "art"
COLLECTIONS = DATA / "collections.json"
WINDOWS_GAMES = DATA / "windows-games.json"
STORE_LIBRARY = DATA / "store-library.json"  # what you own at Epic, GOG and Amazon
PLAYED = DATA / "played"  # one small file per Windows game, written by runner.py
LOGS = DATA / "logs"
EXTRAS = DATA / "extras.json"  # what you think of each new idea
DAYS = DATA / "play-days.json"
CACHE = _xdg("XDG_CACHE_HOME", ".cache")  # safe to delete at any time


def lock_down():
    """Make sure other people who use this computer can't look inside Ember's folders."""
    for folder in (CONFIG, DATA, CACHE):
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        folder.chmod(0o700)


def write_bytes(path, data):
    """Write a file only you can read. A crash can't leave it half-written."""
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    # mkstemp creates the file readable by this user only.
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(data)
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def write_json(path, value):
    write_bytes(path, json.dumps(value, indent=1).encode())


def read_json(path, kind=dict):
    """Read a JSON file. A missing or damaged file gives an empty value."""
    try:
        value = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return kind()
    return value if isinstance(value, kind) else kind()
