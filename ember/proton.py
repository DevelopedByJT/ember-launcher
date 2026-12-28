"""Your own Windows games: what Ember knows about each, and how to run them.

Games run through umu and Proton, the same parts Lutris, Heroic and Steam use. Each
game gets its own Windows folder, so one game's changes can't break another.
Nothing here needs the screen, so runner.py can use it on its own.
"""

import contextlib
import fcntl
import os
import re
import secrets
import shlex
import shutil
import signal
import time
from pathlib import Path

from ember import storage, stores, tools
from ember.sources import HEROIC, HOME, ID_RULES, slot, steam_folders
from ember.tools import Trouble

RECORD = {"name": "", "exe": "", "setup": "", "folder": "", "proton": "", "arguments": "",
          "options": [], "overlay": False, "gamemode": False, "fps": 0, "steam_id": "",
          # Only for games installed from Epic, GOG or Amazon:
          "store": "", "app": "", "path": "", "version": "", "size": 0,
          "shared": False}  # Heroic installed it, so Ember never deletes it

# Every switch the Advanced panel offers, and exactly what each one sets.
OPTIONS = {
    "opengl": ("Older graphics mode", "For a black screen, or a crash as soon as the game opens. Slower.",
               {"PROTON_USE_WINED3D": "1"}),
    "nosync": ("Turn off fast syncing", "For games that freeze, or lose sound after a while.",
               {"PROTON_NO_ESYNC": "1", "PROTON_NO_FSYNC": "1", "PROTON_NO_NTSYNC": "1"}),
    "controller": ("Different controller handling", "For controllers that don't work, or have mixed up buttons.",
                   {"PROTON_USE_SDL": "1"}),
    "memory": ("More memory for old games", "For older games that crash after playing for a while.",
               {"PROTON_FORCE_LARGE_ADDRESS_AWARE": "1"}),
    "wayland": ("Run on Wayland directly", "Experimental. Can feel smoother, but overlays may stop working.",
                {"PROTON_ENABLE_WAYLAND": "1"}),
}
# Extra Windows parts, installed by winetricks. Only these names can be asked for.
ADD_ONS = {
    "vcrun2022": "Visual C++ (most common)",
    "d3dcompiler_47": "DirectX shader compiler",
    "d3dx9": "DirectX 9 parts",
    "dotnet48": ".NET 4.8 (slow to install)",
    "xact": "Older DirectX sound",
    "physx": "PhysX",
    "corefonts": "Windows fonts",
}
TOOLS = {"winecfg": "Windows settings", "control": "Control panel", "taskmgr": "Task manager"}
SKIPPED_FOLDERS = {"windows", "common files", "internet explorer", "windows nt", "windows media player",
                   "_commonredist", "redist", "directx", "temp", "programdata"}
NOT_A_GAME = re.compile(r"unins|setup|install|redist|dxweb|crash|report|update|helper|cefprocess|config|7z",
                        re.IGNORECASE)


# ---------------------------------------------------------------- What Ember knows
def load():
    """Every Windows game, as {id: record}. Anything damaged falls back to its default."""
    found = {}
    for game_id, saved in storage.read_json(storage.WINDOWS_GAMES).items():
        if ID_RULES["windows"].fullmatch(game_id) and isinstance(saved, dict):
            record = {name: saved[name] if type(saved.get(name)) is type(default) else default
                      for name, default in RECORD.items()}
            record["options"] = [name for name in record["options"] if name in OPTIONS]
            found[game_id] = record
    return found


def change(game_id, **values):
    """Save new details for one game."""
    games = load()
    games[game_id] = {**RECORD, **games.get(game_id, {}), **values}
    storage.write_json(storage.WINDOWS_GAMES, games)


def forget(game_id):
    """Take a game off the list. Its files are left alone."""
    games = load()
    games.pop(game_id, None)
    storage.write_json(storage.WINDOWS_GAMES, games)


def program(path, endings=(".exe", ".msi", ".bat")):
    """A Windows program that really exists, or a plain explanation."""
    path = Path(path)
    if not path.is_absolute() or not path.is_file() or path.suffix.lower() not in endings:
        raise Trouble("Choose a Windows program. Its name ends in .exe or .msi")
    return path


def looks_like_setup(path):
    return path.suffix.lower() == ".msi" or bool(re.search(r"setup|install", path.name, re.IGNORECASE))


def guess_name(path):
    """A sensible name from the file, or its folder if the file is called something dull."""
    words = path.stem
    if re.fullmatch(r"(game|start|play|launcher|launch|setup|install(er)?|main|run|autorun|x64|win(32|64)?)", words, re.IGNORECASE):
        words = path.parent.name
    words = re.sub(r"(?i)[_\-. ]*(setup|installer|install|launcher|win64|win32|x64|x86|shipping)\b", "", words)
    words = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", re.sub(r"[_]+", " ", words))
    return re.sub(r"\s+", " ", words).strip(" -.")[:80] or path.parent.name[:80] or "New game"


def add(name, path, parent):
    """Remember a new game and make its folder. Returns its ID."""
    path = program(path)
    name = name.strip()[:120] or guess_name(path)
    game_id = secrets.token_hex(6)
    tidy = re.sub(r"[^\w .-]", "", name, flags=re.ASCII).strip(" .-")[:60] or "Game"
    folder = Path(parent or default_folder()) / tidy
    if folder.exists():
        folder = folder.with_name(f"{tidy} {game_id[:4]}")
    folder.mkdir(parents=True, mode=0o700)
    kind = "setup" if looks_like_setup(path) else "exe"
    change(game_id, name=name, folder=str(folder), **{kind: str(path)})
    return game_id


def add_from_store(store, app, name, found, parent):
    """Remember a game just installed from a store. An older record keeps its options and saves."""
    game_id = slot(f"{store}-{stores.valid(store, app)}")
    record = load().get(game_id)
    if not record:
        tidy = re.sub(r"[^\w .-]", "", name, flags=re.ASCII).strip(" .-")[:60] or "Game"
        folder = Path(parent) / "Windows folders" / f"{tidy} {game_id[:4]}"
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        record = {"name": name, "folder": str(folder), "store": store, "app": app}
    shared = bool(record.get("shared")) and record.get("path") == found["path"]
    change(game_id, **{**record, "shared": shared, **found})


def key(game_id, record):
    return f"{record['store']}-{record['app']}" if record["store"] else f"windows-{game_id}"


def default_folder():
    return HOME / "Games/Ember"


def programs(record):
    """The programs inside a game's Windows folder that might be the game, biggest first."""
    found, start = [], Path(record["folder"]) / "drive_c"
    for folder, inside, files in os.walk(start):  # never follows links out of the folder
        deep = len(Path(folder).relative_to(start).parts)
        inside[:] = [name for name in inside if name.lower() not in SKIPPED_FOLDERS and deep < 7]
        for name in files:
            if name.lower().endswith(".exe") and not NOT_A_GAME.search(name):
                path = Path(folder, name)
                with contextlib.suppress(OSError):  # a broken link
                    found.append((path.stat().st_size, str(path)))
        if len(found) > 300:
            break
    return [path for _, path in sorted(found, reverse=True)[:20]]


# ---------------------------------------------------------------- Proton
def versions():
    """Proton versions on this computer, newest first: {folder: name}."""
    places = [HOME / ".local/share/Steam/compatibilitytools.d", HOME / ".steam/root/compatibilitytools.d",
              Path("/usr/share/steam/compatibilitytools.d"), *(root / "tools/proton" for root in HEROIC)]
    found = {}
    for path in [p for place in places if place.is_dir() for p in place.iterdir()] + [
            p for library in steam_folders() for p in (library / "common").glob("Proton*")]:
        if (path / "proton").is_file() and (path / "toolmanifest.vdf").is_file():
            found.setdefault(str(path.resolve()), path.name)

    def newest(entry):
        return [int(part) if part.isdigit() else 0 for part in re.split(r"(\d+)", entry[1])[1::2]]

    return dict(sorted(found.items(), key=newest, reverse=True))


# ---------------------------------------------------------------- Building a command
def environment(record, tag, default_proton=""):
    env = tools.clean_environment() | (stores.SETTINGS if record["store"] else {})
    chosen = record["proton"] or default_proton
    env |= {
        "WINEPREFIX": record["folder"],
        "PROTONPATH": chosen if chosen in versions() else "GE-Proton",  # umu fetches the newest GE-Proton
        "GAMEID": f"umu-{record['steam_id']}" if record["steam_id"].isdigit() else "umu-default",
        "STORE": "none",
        "WINEDEBUG": "-all,err+module,err+mscoree",  # just enough to explain a missing part
        "EMBER_RUN": tag,
    }
    for name in record["options"]:
        env |= OPTIONS[name][2]
    if record["fps"]:
        env |= dict.fromkeys(("DXVK_FRAME_RATE", "VKD3D_FRAME_RATE"), str(record["fps"]))
    if record["overlay"] and shutil.which("mangohud"):
        env["MANGOHUD"] = "1"
    return env


def command(record, task, extra=""):
    """The command for a task, as a list. Nothing passes through a shell."""
    run = tools.need("umu-run")
    if task == "play":
        try:
            words = shlex.split(record["arguments"])
        except ValueError as error:
            raise Trouble("The launch options have a quote mark without a partner") from error
        wrapper = ["gamemoderun"] if record["gamemode"] and shutil.which("gamemoderun") else []
        if record["store"]:
            return stores.play_command(record, [*wrapper, run], words)
        return [*wrapper, run, str(program(record["exe"], (".exe", ".bat"))), *words]
    if task in ("setup", "file"):
        path = program(extra if task == "file" else record["setup"])
        return [run, "msiexec", "/i", str(path)] if path.suffix.lower() == ".msi" else [run, str(path)]
    if task == "tool" and extra in TOOLS:
        return [run, extra]
    if task == "add" and extra in ADD_ONS:
        return [run, "winetricks", "-q", extra]
    raise Trouble("Ember doesn't know how to do that")


# ---------------------------------------------------------------- Is it running?
def lock_path(game_id):
    return storage.DATA / "running" / game_id


def lock(game_id, patience=0):
    """Hold the "this game is running" lock, or return None if something else has it.

    The system lets go of it when the program ends, even after a crash.
    """
    path = lock_path(game_id)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    file = open(path, "a+", encoding="ascii")
    give_up = time.monotonic() + patience
    while True:
        try:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return file
        except OSError:
            if time.monotonic() >= give_up:
                file.close()
                return None
            time.sleep(0.05)


def is_running(game_id):
    if not lock_path(game_id).is_file():
        return False
    held = lock(game_id)
    if held:
        held.close()
    return held is None


def stop(game_id):
    """Ask the helper to end a game."""
    if is_running(game_id):
        process = storage.read_json(lock_path(game_id), int)
        if process > 1:
            os.kill(process, signal.SIGTERM)


def _programs():
    """Every program of yours that's running now: (number, command, environment)."""
    for process in Path("/proc").glob("[0-9]*"):
        try:
            if process.stat().st_uid == os.getuid():
                yield int(process.name), (process / "cmdline").read_bytes(), (process / "environ").read_bytes()
        except OSError:
            continue  # it has just ended


def _tagged(tag):
    marker = f"EMBER_RUN={tag}".encode()
    return [(number, words) for number, words, settings in _programs()
            if number != os.getpid() and marker in settings.split(b"\0")]


def still_playing(tag):
    """Whether umu is still looking after the game. Some store tools leave as soon as it starts."""
    return any(b"umu-run" in words for _, words in _tagged(tag))


def playing_anything():
    """Whether a game from any launcher is running."""
    return any(b"SteamLaunch\0AppId=" in words or b"HEROIC_APP_NAME=" in settings or b"LUTRIS_GAME_UUID=" in settings
               or (b"EMBER_RUN=" in settings and b"umu-run" in words) or b"EMBER_EMULATOR=" in settings for _, words, settings in _programs())


def end_everything(tag):
    """End every program started for one run, found by the tag in its environment."""
    for how, patience in ((signal.SIGTERM, 4), (signal.SIGKILL, 0)):
        for number, _ in _tagged(tag):
            with contextlib.suppress(OSError):
                os.kill(number, how)
        time.sleep(patience)


# ---------------------------------------------------------------- When something goes wrong
def log_path(game_id):
    return storage.LOGS / f"{game_id}.log"


def read_log(game_id, size=60_000):
    try:
        with open(log_path(game_id), "rb") as file:
            file.seek(max(0, file.seek(0, 2) - size))
            return file.read().decode("utf-8", "replace")
    except OSError:
        return ""


MISSING = re.compile(r"Library (\S+?)\.dll .{0,300}?not found", re.IGNORECASE)
PARTS = ((r"msvc[pr]\d+|vcruntime\d+|concrt\d+", "vcrun2022"), (r"d3dcompiler_47", "d3dcompiler_47"),
         (r"d3dx9_\d+", "d3dx9"), (r"xactengine.*|xaudio.*|x3daudio.*", "xact"), (r"physx.*", "physx"),
         (r"mscoree", "dotnet48"))
CLUES = (
    (r"No space left on device", "The disk is full. Free up some space, then try again.", ""),
    (r"Temporary failure in name resolution|Network is unreachable|Name or service not known",
     "Proton couldn't be downloaded. Check your internet connection.", ""),
    (r"toolmanifest\.vdf not found", "That version of Proton is missing or damaged. Try another one.", "proton"),
    (r"VK_ERROR_|vkCreateInstance|no adapters found|Failed to create D3D1\d device",
     "The graphics didn't start. Older graphics mode may help.", "opengl"),
    (r"Login failed, cannot continue|No saved credentials|not logged in",
     "The store has signed you out. Sign in again in Settings > Stores.", ""),
    (r"Exec format error|Bad EXE format", "This file isn't a Windows program that Proton can run.", ""),
)


def umu_failed(text):
    """umu reports success even when it breaks, so look for its error message instead."""
    return bool(re.search(r"^Traceback \(most recent call last\)", text, re.MULTILINE))


def is_downloading(text):
    """Whether the newest line of a log is umu fetching or unpacking Proton."""
    last = text.rstrip().rsplit("\n", 1)[-1]
    return bool(re.match(r"INFO: .*(download|setting up|extract|resuming|updating|restoring|verifying)", last, re.IGNORECASE))


def clues(text):
    """Likely reasons a game failed, from its log: [{"text", "fix"}]."""
    found = {}
    for library in MISSING.findall(text):
        for pattern, part in PARTS:
            if re.fullmatch(pattern, library.rsplit("\\", 1)[-1], re.IGNORECASE):
                found.setdefault(part, f"A Windows part is missing: {ADD_ONS[part].split(' (')[0]}.")
    result = [{"text": reason, "fix": part} for part, reason in found.items()]
    result += [{"text": reason, "fix": fix} for pattern, reason, fix in CLUES if re.search(pattern, text)]
    if not result and umu_failed(text):
        result.append({"text": "Proton didn't start. Another version may work.", "fix": "proton"})
    return result
