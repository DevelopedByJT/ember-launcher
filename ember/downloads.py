"""Store accounts, and the download queue for games from Epic, GOG and Amazon."""

import contextlib
import os
import re
import signal
import subprocess
import threading
import time
from pathlib import Path

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

from ember import art, heroic, launch, proton, saves, sources, storage, stores, tools
from ember.library import hours, size_text

QUEUE = storage.DATA / "downloads.json"
CHECKED = stores.FOLDER / "checked.json"
KEPT = ("key", "name", "kind", "base")  # what's remembered about a download when Ember closes


class Downloads(QObject):
    changed = Signal()
    accountsChanged = Signal()
    askInstall = Signal(str)  # a game you own was chosen, but isn't installed
    sized = Signal(str, "QVariantMap")
    _progress = Signal(str, "QVariantMap")

    def __init__(self, ember, jobs, transfers, pictures):
        super().__init__(ember)
        self._ember, self.jobs, self.transfers, self._pictures = ember, jobs, transfers, pictures
        self._items = [
            {**{name: str(entry.get(name, "")) for name in KEPT}, "state": "waiting"}
            for entry in storage.read_json(QUEUE, list) if isinstance(entry, dict)
            and str(entry.get("key", "")).split("-")[0] in stores.TOOL]
        self._active, self._process, self._stopping = "", None, threading.Event()
        self._held = self._closing = False  # held: waiting for you to finish playing
        self.importing = False  # games are being brought in from Heroic
        self._busy, self._updates = "", []
        self._accounts = stores.accounts()
        self._progress.connect(self._show_progress)
        self._watch = QTimer(self, interval=5000)
        self._watch.timeout.connect(self._look_for_games)

    def begin(self):
        """Called once the first scan is done."""
        self._next()
        if self._accounts and time.time() - storage.read_json(CHECKED).get("at", 0) > 12 * 3600:
            for store in self._accounts:
                self.refresh(store, quietly=True)
            self.checkUpdates(quietly=True)
            storage.write_json(CHECKED, {"at": int(time.time())})

    # ------------------------------------------------------------ Accounts
    def _work(self, saying, job, done):
        """Do one account job at a time, and say what's happening."""
        self._busy = saying
        self.accountsChanged.emit()

        def finished(result, error):
            self._busy = ""
            if error:
                self._ember.message.emit(self._ember.plain(error))
            else:
                done(result)
            self.accountsChanged.emit()

        self.jobs.run(job, finished)

    @Slot(str)
    def openSignIn(self, store):
        """Open the store's own sign-in page in your browser."""
        if store not in stores.TOOL:
            return

        def job():
            tools.get(stores.TOOL[store])
            return stores.login_page(store)

        self._work("Getting the sign-in page ready", job, lambda page: launch.start(["xdg-open", page]))

    @Slot(str, str)
    def signIn(self, store, pasted):
        def done(name):
            self._accounts = stores.accounts()
            self._ember.message.emit(f"Signed in to {sources.STORES[store]} as {name}")
            QTimer.singleShot(0, lambda: self.refresh(store))

        if store in stores.TOOL:
            self._work("Signing in", lambda: stores.sign_in(store, pasted), done)

    @Slot(str)
    def signOut(self, store):
        def done(_result):
            self._accounts = stores.accounts()
            self._ember.message.emit(f"Signed out of {sources.STORES[store]}. Installed games stay installed.")
            self._ember.scan()

        if store in self._accounts:
            self._work("Signing out", lambda: stores.sign_out(store), done)

    @Slot(str)
    def refresh(self, store, quietly=False):
        """Fetch the games you own, then any covers Ember doesn't have."""

        def job():
            tools.get(stores.TOOL[store])
            return stores.library(store)

        def done(count):
            if not quietly:
                self._ember.message.emit(f"Found {count} games in your {sources.STORES[store]} library")
            self._ember.scan()
            self._fetch_covers(store)

        if store in self._accounts:
            self._work(f"Getting your {sources.STORES[store]} games. The first time can take a few minutes.", job, done)

    def _fetch_covers(self, store):
        for app, details in storage.read_json(storage.STORE_LIBRARY).get(store, {}).items():
            game = sources.Game(store, app, details["name"])
            if art.find(game)["cover"]:
                continue

            def job(game=game, details=details):
                cover, wide = details["cover"], details["wide"]
                if game.store == "gog":
                    cover, wide = stores.gog_pictures(game.id)
                return art.download_missing(game, {"cover": [cover] if cover else [], "wide": [wide] if wide else []})

            self._pictures.run(job, lambda added, _error, key=game.key: added and self._ember.refresh(key))

    # ------------------------------------------------------------ The queue
    def _find(self, key):
        return next((item for item in self._items if item["key"] == key), None)

    def _save(self):
        storage.write_json(QUEUE, [{name: item[name] for name in KEPT} for item in self._items
                                   if item["state"] in ("waiting", "working", "paused")])
        self.changed.emit()

    @Slot(str)
    def look(self, key):
        """Find out how big a game is, before you choose to install it."""
        game = self._ember.game_by_key(key)

        def job():
            tools.get(stores.TOOL[game.store])
            return stores.details(game.store, game.id)

        def done(found, error):
            found = found or {}
            self.sized.emit(key, {"download": size_text(found.get("download", 0)), "disk": size_text(found.get("disk", 0)),
                                  "bytes": found.get("disk", 0), "problem": self._ember.plain(error) if error else ""})

        if game:
            self.jobs.run(job, done)

    transferring = property(lambda self: bool(self._active))

    def folder(self):
        return self._ember.setting("windows_folder") or str(proton.default_folder())

    @Slot(str)
    def install(self, key, kind="install"):
        game = self._ember.game_by_key(key)
        if not game or game.store not in stores.TOOL or (kind == "install" and game.store not in self._accounts):
            return
        self._items = [item for item in self._items if item["key"] != key]
        self._items.append({"key": key, "name": game.name, "kind": kind, "base": self.folder(), "state": "waiting"})
        self._save()
        self._next()

    def carry_on(self):
        self._next()

    def _next(self):
        """Start the first game that's waiting, unless something else is going on."""
        waiting = next((item for item in self._items if item["state"] == "waiting"), None)
        if not waiting or self._active or self._closing or self.importing:
            return
        self._watch.start()
        self._look_for_games(start=False)
        if self._held:
            return
        self._active = waiting["key"]
        self._stopping.clear()
        waiting.update(state="working", percent=0.0, left=0, speed=0.0, problem="")
        self._save()
        self.transfers.run(lambda: self._transfer(dict(waiting)), self._finished)

    def _transfer(self, item):
        """Runs away from the screen: download one game and check that it really arrived."""
        store, _, app = item["key"].partition("-")
        old = proton.load().get(sources.slot(item["key"]), {}) if item["kind"] == "update" else {}
        tools.get(stores.TOOL[store])
        facts = stores.details(store, app)
        base = Path(item["base"])
        base.mkdir(parents=True, exist_ok=True)
        free, _ = saves.room(base)
        if not old and facts["disk"] * 1.05 > free:
            raise tools.Trouble(f"It needs {size_text(facts['disk'])}, but only {size_text(free)} is free there")
        if store == "gog" and not (old or facts["folder"]):
            raise tools.Trouble("GOG doesn't offer this game to other launchers. Download its installer, then add it "
                                "with Add a game.")
        path = old.get("path") or (str(base / facts["folder"]) if store == "gog" else "")
        if self._stopping.is_set():
            return None
        process = subprocess.Popen(
            stores.install_command(store, app, str(base), old.get("path", "")), env=stores.environment(),
            cwd=stores.FOLDER, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, errors="replace", start_new_session=True)
        self._process, lines = process, []
        for line in process.stdout:
            if found := stores.progress(line):
                self._progress.emit(item["key"], found)
            elif line.strip():
                lines = [*lines[-30:], line.strip()]
        code = process.wait()
        self._process = None
        if self._stopping.is_set():
            return None
        found = stores.installed(store, app, path)
        if code or not found:
            wrong = [line for line in lines if "ERROR" in line or "CRITICAL" in line or "Error" in line]
            reason = re.sub(r"^\[[^]]*\]\s*|\b(ERROR|CRITICAL)\b\s*(\[[^]]*\])?:?\s*", "", (wrong or lines or [""])[-1])
            raise tools.Trouble(f"The store's tool stopped: {reason[:250]}" if reason else "The download stopped")
        return {**found, "version": found["version"] or facts.get("version", ""), "size": found["size"] or facts["disk"]}

    def _finished(self, found, error):
        item, self._active = self._find(self._active), ""
        if item and found:
            item.update(state="done", percent=100.0)
            store, _, app = item["key"].partition("-")
            proton.add_from_store(store, app, item["name"], found, item["base"])
            self._updates = [key for key in self._updates if key != item["key"]]
            self._ember.message.emit(f"{item['name']} is ready to play" if item["kind"] == "install"
                                     else f"{item['name']} is up to date")
            self._ember.windows_changed()
        elif item and error:
            item.update(state="failed", problem=self._ember.plain(error))
            self._ember.message.emit(f"{item['name']} didn't download. See the Downloads page.")
        elif item and item["state"] == "working":  # stopped because you started a game, or closed Ember
            item["state"] = "waiting"
        self._save()
        self._next()

    @Slot(str, "QVariantMap")
    def _show_progress(self, key, found):
        item = self._find(key)
        if item:
            item.update(found)
            if "speed" in found or found.get("percent") == 100.0:  # the last line of each update
                self.changed.emit()

    def _stop(self):
        """Ask the download to stop tidily, and insist after a while."""
        self._stopping.set()
        process = self._process
        if not process:
            return

        def send(how):
            if process.poll() is None:
                with contextlib.suppress(OSError):
                    os.killpg(process.pid, how)

        send(signal.SIGINT)
        QTimer.singleShot(8000, lambda: send(signal.SIGKILL))

    @Slot(str)
    def pause(self, key):
        item = self._find(key)
        if item and item["state"] in ("waiting", "working"):
            working, item["state"] = item["state"] == "working", "paused"
            if working:
                self._stop()
            self._save()

    @Slot(str)
    def resume(self, key):
        item = self._find(key)
        if item and item["state"] in ("paused", "failed"):
            item["state"] = "waiting"
            self._save()
            self._next()

    @Slot(str)
    def first(self, key):
        """Move a waiting game to the front of the queue."""
        item = self._find(key)
        if item:
            self._items.sort(key=lambda other: other is not item)
            self._save()

    @Slot(str)
    def remove(self, key):
        """Take a game off the list. Anything already downloaded stays, so it can carry on later."""
        if key == self._active:
            self._stop()
        self._items = [item for item in self._items if item["key"] != key]
        self._save()

    @Slot()
    def tidy(self):
        self._items = [item for item in self._items if item["state"] not in ("done", "failed")]
        self._save()

    def _look_for_games(self, start=True):
        """Hold downloads while you play, if you've asked for that."""
        if not any(item["state"] in ("waiting", "working") for item in self._items):
            self._watch.stop()
            return
        held = self._ember.setting("pause_while_playing") and proton.playing_anything()
        if held != self._held:
            self._held = held
            if held and self._active:
                self._stop()
            self.changed.emit()
        if not held and start:
            self._next()

    # ------------------------------------------------------------ Updates and removing
    def _ours(self):
        return {(record["store"], record["app"]): record["version"] for record in proton.load().values()
                if record["store"] in self._accounts and record["path"]}

    @Slot()
    def checkUpdates(self, quietly=False):
        def done(found):
            self._updates = [f"{store}-{app}" for store, app in found]
            if not quietly or found:
                count = len(found)
                self._ember.message.emit(f"{count} game{'s' * (count != 1)} can be updated. See the Downloads page."
                                         if count else "Everything is up to date")
            self.changed.emit()

        games = self._ours()
        if games:
            self._work("Checking for updates", lambda: stores.updates(games), done)
        elif not quietly:
            self._ember.message.emit("No games installed by Ember yet")

    @Slot(str)
    def update(self, key):
        self.install(key, "update")

    @Slot(str)
    def uninstall(self, key):
        """Delete an installed game's files. The screen asks you to confirm first."""
        record = proton.load().get(sources.slot(key))
        if not record or not record["path"] or key == self._active or self._ember.windows_running(key):
            self._ember.message.emit("Close the game first, or wait for its download to finish")
            return

        if record["shared"]:
            heroic.hand_back(key)
            self._ember.message.emit(f"{record['name']} is back with Heroic. Nothing was deleted.")
            self._ember.windows_changed()
            self._ember.heroic_import.refresh()
            return

        def done(_result):
            proton.change(sources.slot(key), path="", version="", size=0)
            self._ember.message.emit(f"{record['name']} was removed. Its Windows folder, with any saves, is kept.")
            self._ember.windows_changed()

        self._work(f"Removing {record['name']}", lambda: stores.uninstall(record["store"], record["app"], record["path"]), done)

    # ------------------------------------------------------------ What the screens see
    def _list(self):
        shown = []
        for item in self._items:
            left, speed, state = item.get("left", 0), item.get("speed", 0.0), item["state"]
            words = {
                "waiting": "Waiting for you to finish playing" if self._held else "Waiting",
                "paused": "Paused", "done": "Finished", "failed": item.get("problem", ""),
                "working": f"{speed:.1f} MB/s     {hours(left) or 'Less than a minute'} left" if speed else "Getting ready",
            }[state]
            shown.append({**item, "words": words, "percent": item.get("percent", 0.0), "update": item["kind"] == "update"})
        return shown

    def _update_list(self):
        games = [self._ember.game_by_key(key) for key in self._updates]
        return [{"key": game.key, "name": game.name} for game in games if game and not (
            (item := self._find(game.key)) and item["state"] in ("waiting", "working", "paused"))]

    def _account_list(self):
        owned = storage.read_json(storage.STORE_LIBRARY)
        return [{"id": store, "name": sources.STORES[store], "account": self._accounts.get(store, ""),
                 "count": len(owned.get(store) or {})} for store in stores.TOOL]

    @Slot(result="QVariantMap")
    def space(self):
        """How full your game drives are, and which games take the most room."""
        games = sorted((game for game in self._ember.games() if game.installed and game.size), key=lambda g: -g.size)
        drives = {}
        for folder in [self.folder(), *(game.folder for game in games if game.folder)]:
            place = Path(folder)
            while not os.path.ismount(place) and place != place.parent:
                place = place.parent
            if str(place) not in drives:
                with contextlib.suppress(OSError):
                    free, total = saves.room(place)
                    name = "Main drive" if place in (Path("/"), Path("/home")) else place.name.replace("_", " ")
                    drives[str(place)] = {"name": name, "free": size_text(free), "total": size_text(total),
                                          "full": 1 - free / max(1, total)}
        return {"drives": list(drives.values()), "free": size_text(saves.room(self.folder())[0]),
                "freeBytes": saves.room(self.folder())[0], "games": [
            {"key": game.key, "name": game.name, "size": size_text(game.size), "share": game.size / games[0].size,
             "ours": game.ours and game.store in stores.TOOL} for game in games[:12]]}

    def close(self):
        self._closing = True
        self._save()
        process = self._process
        self._stopping.set()
        if process:
            with contextlib.suppress(OSError):
                os.killpg(process.pid, signal.SIGINT)
            try:
                process.wait(6)
            except subprocess.TimeoutExpired:
                with contextlib.suppress(OSError):
                    os.killpg(process.pid, signal.SIGKILL)

    items = Property("QVariantList", _list, notify=changed)
    updates = Property("QVariantList", _update_list, notify=changed)
    active = Property(int, lambda self: sum(i["state"] in ("waiting", "working", "paused") for i in self._items), notify=changed)
    accounts = Property("QVariantList", _account_list, notify=accountsChanged)
    busy = Property(str, lambda self: self._busy, notify=accountsChanged)
