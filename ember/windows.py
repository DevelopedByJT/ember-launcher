"""Connects the Windows game windows (add, options, fix) to proton.py."""

import shutil
import time
from pathlib import Path

from PySide6.QtCore import Property, QObject, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices

from ember import launch, proton, report, sources, storage, tools

SWITCHES = {"overlay": bool, "gamemode": bool, "proton": str, "arguments": str, "fps": int, "name": str}


class WindowsGames(QObject):
    changed = Signal()  # a game was added, changed, started or ended
    found = Signal(str, "QVariantList")  # programs a finished installer left behind
    trouble = Signal(str)  # a game closed almost straight away

    def __init__(self, ember, jobs):
        super().__init__(ember)
        self._ember, self._jobs = ember, jobs
        self._records, self._running = proton.load(), set()
        self._versions, self._downloading = proton.versions(), False
        self._watch = QTimer(self, interval=1500)
        self._watch.timeout.connect(self._look)
        self._look()

    def is_running(self, key):
        return self._id(key) in self._running

    @staticmethod
    def _id(key):
        return key.removeprefix("windows-") if key.startswith("windows-") else sources.slot(key)

    def _key(self, game_id):
        return proton.key(game_id, self._records[game_id])

    # ------------------------------------------------------------ Running things
    def _look(self):
        """See which helpers are still going, and deal with any that just finished."""
        now = {game_id for game_id in self._records if proton.is_running(game_id)}
        if now != self._running:
            ended, self._running = self._running - now, now
            self.changed.emit()
            for game_id in ended:
                self._ended(game_id)
        self._say_if_downloading(now)
        if bool(now) != self._watch.isActive():
            self._watch.start() if now else self._watch.stop()

    def _say_if_downloading(self, running):
        """The first start fetches Proton, so say so instead of leaving a silent wait."""
        getting = any(proton.is_downloading(proton.read_log(game_id, 2000)) for game_id in running)
        if getting != self._downloading:
            self._downloading = getting
            self._ember.set_busy("Downloading Proton. This can take several minutes, but only the first time." if getting else "")

    def _ended(self, game_id):
        result = storage.read_json(storage.DATA / "results" / f"{game_id}.json")
        record = self._records.get(game_id)
        if not record or result.get("stopped"):
            return
        task, failed = result.get("task"), result.get("failed")
        if task == "play" and result.get("seconds", 99) < 25:
            self.trouble.emit(self._key(game_id))
        elif task == "play":
            self._ember.vault.played(self._key(game_id))
        elif task == "setup" and not record["exe"]:
            self.findPrograms(self._key(game_id))
        elif task == "add":
            self._ember.message.emit("That didn't install. Fix this game > What went wrong has the details."
                                     if failed else "Installed. Try the game again.")

    def run(self, task, game_id, extra="", saying=""):
        """Start the helper, downloading umu first if it's missing."""
        if game_id in self._running:
            self._ember.message.emit(f"{self._records[game_id]['name']} is already running")
            return

        def ready(_result, error):
            self._ember.set_busy("")
            if error:
                self._ember.message.emit(self._ember.plain(error))
            elif launch.start(launch.helper(task, game_id, extra)):
                first = "" if self._versions else " The first start downloads Proton, which can take several minutes."
                self._ember.message.emit(saying + first)
                self._watch.start()
            else:
                self._ember.message.emit("Ember's helper couldn't start")

        if tools.path("umu-run"):
            ready(None, None)
        else:
            self._ember.set_busy("Getting umu, the part that runs Windows games")
            self._jobs.run(lambda: tools.get("umu-run"), ready)

    def play(self, game):
        game_id = self._id(game.key)
        record = self._records.get(game_id)
        if record and not (record["exe"] or record["store"]):
            self.findPrograms(game.key)
            return False
        steam_id = self._ember.details(game.key).get("steamId", "")
        if record and steam_id != record["steam_id"]:
            self._save(game_id, steam_id=steam_id)  # lets umu apply known fixes for this game
        self.run("play", game_id, saying=f"Starting {game.name}.")
        return True

    # ------------------------------------------------------------ Adding a game
    @Slot(QUrl, result="QVariantMap")
    def guess(self, url):
        """What a chosen file looks like, to fill in the form."""
        try:
            path = proton.program(url.toLocalFile())
        except ValueError as error:
            return {"problem": str(error)}
        return {"path": str(path), "name": proton.guess_name(path), "setup": proton.looks_like_setup(path)}

    @Slot(str, str)
    def add(self, name, path):
        try:
            game_id = proton.add(name, path, self._ember.setting("windows_folder"))
        except (OSError, ValueError) as error:
            self._ember.message.emit(str(error) if isinstance(error, ValueError)
                                     else "Ember can't write to the folder for Windows games. Change it in Settings.")
            return
        self.reload()
        record = self._records[game_id]
        if record["setup"]:
            self.run("setup", game_id, saying=f"Starting the installer for {record['name']}. "
                                              "You can leave its install folder as it is.")
        else:
            self._ember.message.emit(f"{record['name']} is in your library")

    @Slot(str)
    def installAgain(self, key):
        self.run("setup", self._id(key), saying="Starting the installer")

    @Slot(str)
    def findPrograms(self, key):
        record = self._records.get(self._id(key))
        if record:
            self._jobs.run(lambda: proton.programs(record), lambda paths, _error: self.found.emit(key, [
                {"path": path, "name": Path(path).name,
                 "folder": str(Path(path).parent.relative_to(Path(record["folder"]) / "drive_c"))}
                for path in paths or []]))

    @Slot(str, str)
    def useProgram(self, key, path):
        try:
            path = proton.program(path, (".exe", ".bat"))
        except ValueError as error:
            self._ember.message.emit(str(error))
            return
        self._save(self._id(key), exe=str(path))
        self._ember.message.emit("Ready to play")

    @Slot(str, QUrl)
    def useFile(self, key, url):
        self.useProgram(key, url.toLocalFile())

    # ------------------------------------------------------------ Options
    def reload(self):
        self._records, self._versions = proton.load(), proton.versions()
        self.changed.emit()
        self._ember.scan()

    def _save(self, game_id, **values):
        if game_id in self._records:
            proton.change(game_id, **values)
            self.reload()

    @Slot(str, str, "QVariant")
    def set(self, key, name, value):
        kind = SWITCHES.get(name)
        if not kind:
            return
        value = kind(value)
        if (name == "proton" and value and value not in self._versions) or (name == "name" and not value.strip()):
            return
        self._save(self._id(key), **{name: min(500, max(0, value)) if name == "fps" else
                                     value[:500] if kind is str else value})

    @Slot(str, str, bool)
    def option(self, key, name, on):
        record = self._records.get(self._id(key))
        if record and name in proton.OPTIONS:
            self._save(self._id(key), options=[n for n in proton.OPTIONS if (on if n == name else n in record["options"])])

    @Slot(str, str)
    def tool(self, key, name):
        self.run("tool", self._id(key), name, saying=f"Opening {proton.TOOLS.get(name, name).lower()}.")

    @Slot(str, str)
    def addOn(self, key, name):
        record = self._records.get(self._id(key), {})
        chosen = record.get("proton") or self._ember.setting("proton")
        if chosen and not (Path(chosen) / "protonfixes").is_dir():
            self._ember.message.emit("Only GE-Proton can install extra parts. Choose one in Game options first.")
            return
        self.run("add", self._id(key), name, saying=f"Installing {proton.ADD_ONS.get(name, name)}. Ember will tell you when it's done.")

    @Slot(str, QUrl)
    def runFile(self, key, url):
        self.run("file", self._id(key), url.toLocalFile(), saying="Starting that file inside the game's Windows folder.")

    @Slot(str)
    def openFolder(self, key):
        record = self._records.get(self._id(key))
        if record and Path(record["folder"]).is_dir():
            inside = Path(record["folder"]) / "drive_c"
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(inside if inside.is_dir() else record["folder"])))

    @Slot(str)
    def stop(self, key):
        proton.stop(self._id(key))
        self._ember.message.emit("Stopping the game")

    @Slot(str)
    def remove(self, key):
        """Take a game off the list. Its files stay where they are."""
        record = self._records.get(self._id(key))
        if record and not self.is_running(key):
            proton.forget(self._id(key))
            self.reload()
            self._ember.message.emit(f"Removed from Ember. Its files are still in {record['folder']}")

    # ------------------------------------------------------------ Fixing a game
    @Slot(str)
    def tryAnotherProton(self, key):
        """Move on to the next Proton version, and start the game with it."""
        record = self._records.get(self._id(key))
        if not record:
            return
        choices = ["", *self._versions]
        now = record["proton"] if record["proton"] in choices else ""
        following = choices[(choices.index(now) + 1) % len(choices)]
        self._save(self._id(key), proton=following)
        self.run("play", self._id(key), saying=f"Trying {self._versions.get(following, 'the newest GE-Proton')}.")

    @Slot(str)
    def freshStart(self, key):
        """Give a game a new Windows folder. The old one is renamed, never deleted."""
        record = self._records.get(self._id(key))
        if not record or self.is_running(key):
            return
        folder = Path(record["folder"])
        if folder in Path(record["exe"]).parents:
            self._ember.message.emit("This game is installed inside its Windows folder, so a fresh one would lose the game")
            return
        old = folder.with_name(f"{folder.name} (old {time.strftime('%Y-%m-%d %H.%M')})")
        try:
            folder.rename(old)
            folder.mkdir(mode=0o700)
        except OSError:
            self._ember.message.emit("The folder couldn't be renamed. Close the game and try again.")
            return
        self._ember.message.emit(f"Done. Saved games may still be in “{old.name}”.")

    @Slot(str, result="QVariantMap")
    def report(self, key):
        """The end of the last log, and what Ember makes of it."""
        text = proton.read_log(self._id(key))
        return {"log": report.private(text[-12_000:]) or "Nothing yet. Start the game once, then look here.",
                "clues": proton.clues(text)}

    def _games(self):
        return {self._key(game_id): {
            **record, "running": game_id in self._running, "own": Path(record["folder"]) in Path(record["exe"] or "/").parents,
        } for game_id, record in self._records.items()}

    def _protons(self):
        return [{"path": "", "name": "Newest GE-Proton (recommended)"},
                *({"path": path, "name": name} for path, name in self._versions.items())]

    games = Property("QVariantMap", _games, notify=changed)
    versions = Property("QVariantList", _protons, notify=changed)
    options = Property("QVariantList", lambda self: [
        {"id": name, "title": title, "detail": detail} for name, (title, detail, _env) in proton.OPTIONS.items()], constant=True)
    addOns = Property("QVariantList", lambda self: [{"id": i, "title": t} for i, t in proton.ADD_ONS.items()], constant=True)
    tools = Property("QVariantList", lambda self: [{"id": i, "title": t} for i, t in proton.TOOLS.items()], constant=True)
    hasOverlay = Property(bool, lambda self: bool(shutil.which("mangohud")), constant=True)
    hasGameMode = Property(bool, lambda self: bool(shutil.which("gamemoderun")), constant=True)
    defaultFolder = Property(str, lambda self: str(proton.default_folder()), constant=True)
