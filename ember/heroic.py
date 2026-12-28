"""Brings games Heroic has installed into Ember, without downloading them again.

Heroic's files are only ever read. Ember uses the same game folder, and takes its own copy
of the game's Windows folder, which is where most saved games are. Handing a game back to
Heroic only makes Ember forget it. Nothing is deleted.
"""

import os
import shlex
import shutil
from pathlib import Path

from PySide6.QtCore import Property, QObject, Signal, Slot

from ember import proton, saves, sources, storage, stores
from ember.library import size_text
from ember.sources import HEROIC, HOME, STORES, read_json, slot
from ember.tools import Trouble

NOTES = {"epic": "legendaryConfig/legendary", "gog": "gogdlConfig/heroic_gogdl", "amazon": "nile_config/nile"}
OURS = {"epic": stores.FOLDER / "epic", "gog": stores.FOLDER / "gog/heroic_gogdl", "amazon": stores.FOLDER / "amazon/nile"}


# ---------------------------------------------------------------- What Heroic has
def _entry(root, store, app):
    """What Heroic wrote down when it installed a game."""
    if store == "epic":
        return read_json(root / NOTES["epic"] / "installed.json").get(app) or {}
    games = (read_json(root / "gog_store/installed.json").get("installed", []) if store == "gog"
             else read_json(root / NOTES["amazon"] / "installed.json", list))
    name = "appName" if store == "gog" else "id"
    return next((game for game in games if str(game.get(name)) == app), {})


def _problem(root, game, owned):
    """Why a game has to stay with Heroic, or "" if Ember can run it."""
    if game.store not in stores.accounts():
        return f"Sign in to {STORES[game.store]} first"
    if not Path(game.folder).is_absolute() or not Path(game.folder).is_dir():
        return "Its folder is missing. Is its drive connected?"
    platform = str(_entry(root, game.store, game.id).get("platform") or "windows").lower()
    if platform not in ("windows", "win32"):
        return "This is the Linux version, which plays best through Heroic"
    if game.id not in owned.get(game.store, {}):
        details = read_json(root / NOTES["epic"] / "metadata" / f"{game.id}.json").get("metadata") or {}
        if (details.get("customAttributes") or {}).get("ThirdPartyManagedApp"):
            return "Needs the EA app or Ubisoft Connect, which Heroic looks after"
        return f"Not in the {STORES[game.store]} account you've signed in to here. Try Refresh in Settings > Stores"
    if game.store == "gog" and not (Path(game.folder) / f"goggame-{game.id}.info").is_file():
        return "GOG's label is missing from its folder, so Ember can't start it"
    return ""


def games():
    """Every store game that's still run by Heroic: [(root, game, why it can't move)]."""
    owned, ours, found = read_json(storage.STORE_LIBRARY), proton.load(), {}
    for root in HEROIC:
        for game in sources.collect(sources.heroic_games(root)):
            if game.store in stores.TOOL and not ours.get(slot(game.key), {}).get("path"):
                found.setdefault(game.key, (root, game, _problem(root, game, owned)))
    return sorted(found.values(), key=lambda row: (bool(row[2]), row[1].name.casefold()))


# ---------------------------------------------------------------- Its Windows folder
def _settings(root, app):
    """Heroic's own settings for one game: (its Windows folder or None, Proton version, launch options)."""
    chosen = read_json(root / "GamesConfig" / f"{app}.json").get(app)
    chosen = chosen if isinstance(chosen, dict) else {}
    place = str(chosen.get("winePrefix") or "").replace("~", str(HOME), 1)
    folder = next((path for path in (Path(place) / "pfx", Path(place)) if (path / "drive_c").is_dir() and not path.is_symlink()), None)
    wine = chosen.get("wineVersion") if isinstance(chosen.get("wineVersion"), dict) else {}
    version = str(Path(str(wine.get("bin") or "/")).parent.resolve())
    options = str(chosen.get("launcherArgs") or "")
    try:
        shlex.split(options)
    except ValueError:
        options = ""
    return folder if place.startswith("/") else None, version if version in proton.versions() else "", options


def _skip(folder, names):
    """Leave out temporary files, and anything that isn't an ordinary file, folder or link."""
    here = Path(folder)
    return {name for name in names if (name == "Temp" and "users" in here.parts) or name in ("pfx", "pfx.lock", "shadercache")
            or not ((here / name).is_symlink() or (here / name).is_file() or (here / name).is_dir())}


def copy_windows_folder(source, target):
    """Copy a whole Windows folder. It only appears under its real name once it's complete."""
    size = sum(file.lstat().st_size for file in source.rglob("*") if file.is_file() and not file.is_symlink())
    free, _ = saves.room(target)
    if size * 1.1 > free:
        raise Trouble(f"Copying its saves needs {size_text(size)}, but only {size_text(free)} is free there")
    part = target.with_name(f"{target.name}.part")
    shutil.rmtree(part, ignore_errors=True)
    try:
        shutil.copytree(source, part, symlinks=True, ignore=_skip)
        for name in ("version", "config_info", "tracked_files"):  # Proton's own notes sit one folder up
            if source.name == "pfx" and (source.parent / name).is_file():
                shutil.copy2(source.parent / name, part / name)
        for link in (path for path in part.rglob("*") if path.is_symlink()):  # none may lead back into Heroic's copy
            if os.path.isabs(aim := os.readlink(link)) and Path(aim).is_relative_to(source):
                link.unlink()
                link.symlink_to(os.path.relpath(part / Path(aim).relative_to(source), link.parent))
        part.chmod(0o700)
        if target.is_dir():
            target.rmdir()  # only ever an empty one
        part.rename(target)
    except (OSError, shutil.Error) as error:
        shutil.rmtree(part, ignore_errors=True)
        raise Trouble("Its Windows folder couldn't be copied. Close the game and Heroic, then try again.") from error


# ---------------------------------------------------------------- Moving one game
def _copy_notes(root, store, app, entry):
    """Give Ember's copy of the store's tool the same notes Heroic's has."""
    theirs, ours = root / NOTES[store], OURS[store]
    names = {"epic": [*(f"manifests/{path.name}" for path in (theirs / "manifests").glob(f"{app}_*.manifest")), f"metadata/{app}.json"],
             "gog": [f"manifests/{app}"], "amazon": [f"manifests/{app}.raw"]}[store]
    for name in names:
        if (theirs / name).is_file() and not (ours / name).exists():
            storage.write_bytes(ours / name, (theirs / name).read_bytes())
    if store == "epic":
        add_ons = {name: other for name, other in read_json(theirs / "installed.json").items() if isinstance(other, dict)
                   and other.get("is_dlc") and other.get("install_path") == entry["install_path"]}
        mine = {name: {**other, "save_path": None} for name, other in {**add_ons, app: entry}.items()}
        storage.write_json(ours / "installed.json", read_json(ours / "installed.json") | mine)
    elif store == "amazon":
        others = [game for game in read_json(ours / "installed.json", list) if game.get("id") != app]
        storage.write_json(ours / "installed.json", [*others, entry])


def bring(key, parent):
    """Let Ember run a game Heroic installed. Returns whether its saves came too."""
    root, game, problem = next((row for row in games() if row[1].key == key), (None, None, "Heroic doesn't have that game any more"))
    if problem:
        raise Trouble(f"{game.name}: {problem}" if game else problem)
    entry, game_id = _entry(root, game.store, game.id), slot(key)
    windows, version, options = _settings(root, game.id)
    proton.add_from_store(game.store, game.id, game.name, {"path": ""}, parent)
    record = proton.load()[game_id]
    folder, fresh = Path(record["folder"]), not (Path(record["folder"]) / "drive_c").is_dir()
    if windows and fresh:  # a folder Ember already has may hold newer saves, so it's left alone
        copy_windows_folder(windows, folder)
    _copy_notes(root, game.store, game.id, entry)
    minutes = next((notes for app, notes in sources.heroic_times(root) if app == game.id), {})
    played = storage.PLAYED / f"windows-{game_id}.json"
    if minutes and not played.is_file():
        storage.write_json(played, {"minutes": minutes["minutes"], "last": minutes["last_played"]})
    proton.change(game_id, path=game.folder, size=game.size or sources.number(entry.get("install_size_bytes")), shared=True,
                  version=str(entry.get("buildId" if game.store == "gog" else "version") or ""),
                  proton=record["proton"] or version, arguments=record["arguments"] or options)
    return bool(windows) or not fresh


def hand_back(key):
    """Forget a game that came from Heroic. The game, and both Windows folders, stay where they are."""
    record = proton.load().get(slot(key)) or {}
    if not record.get("shared"):
        raise Trouble("That game didn't come from Heroic")
    ours = OURS[record["store"]]
    if record["store"] == "epic":
        storage.write_json(ours / "installed.json", {
            app: entry for app, entry in read_json(ours / "installed.json").items() if entry.get("install_path") != record["path"]})
    elif record["store"] == "amazon":
        storage.write_json(ours / "installed.json", [
            game for game in read_json(ours / "installed.json", list) if game.get("id") != record["app"]])
    else:
        (ours / "manifests" / record["app"]).unlink(missing_ok=True)  # Ember's own copy
    proton.change(slot(key), path="", version="", size=0, shared=False)


# ---------------------------------------------------------------- What the screens use
class Heroic(QObject):
    changed = Signal()

    def __init__(self, ember, downloads):
        super().__init__(ember)
        self._ember, self._downloads, self._rows, self._working = ember, downloads, [], ""

    @Slot()
    def refresh(self):
        def done(rows, _error):
            self._rows = [{"key": game.key, "name": game.name, "store": STORES[game.store], "size": size_text(game.size),
                           "problem": problem} for _root, game, problem in rows or []]
            self.changed.emit()

        self._downloads.jobs.run(games, done)

    @Slot("QStringList")
    def bring(self, keys):
        """Bring the chosen games in, one after another."""
        if self._working or not keys:
            return
        if self._downloads.transferring or proton.playing_anything():
            self._ember.message.emit("Close your game first, and let any downloads finish")
            return
        names = {row["key"]: row["name"] for row in self._rows}
        moved, fresh, failed, parent = [], [], [], self._downloads.folder()

        self._downloads.importing = True  # no download may start until this is done

        def step(number):
            if number == len(keys):
                self._working, self._downloads.importing = "", False
                self._ember.message.emit(_summary(moved, fresh, failed))
                self._ember.windows_changed()
                self.refresh()
                self._downloads.carry_on()
                return
            key = keys[number]
            self._working = f"Bringing in {names.get(key, 'a game')}     {number + 1} of {len(keys)}"
            self.changed.emit()

            def done(with_saves, error):
                if error:
                    failed.append(self._ember.plain(error))
                else:
                    moved.append(names[key])
                    if not with_saves:
                        fresh.append(names[key])
                step(number + 1)

            self._downloads.jobs.run(lambda: bring(key, parent), done)

        step(0)

    rows = Property("QVariantList", lambda self: self._rows, notify=changed)
    ready = Property(int, lambda self: sum(not row["problem"] for row in self._rows), notify=changed)
    working = Property(str, lambda self: self._working, notify=changed)


def _summary(moved, fresh, failed):
    count = len(moved)
    words = [f"{count} game{'s' * (count != 1)} brought in. Play {'them' if count != 1 else 'it'} here from now on, so your saves stay together."] if moved else []
    if fresh:
        words.append(f"No saves were found for {', '.join(fresh[:3])}.")
    return " ".join([*words, *failed[:2]])
