"""Backups: your games' saves, and Ember's own settings."""

import time
from calendar import timegm
from pathlib import Path

from PySide6.QtCore import Property, QObject, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices

from ember import backup, saves, storage, tools
from ember.library import size_text, when

LAST = saves.SETTINGS / "last.json"


class Vault(QObject):
    changed = Signal()
    listed = Signal(str, "QVariantMap")  # the saved copies of one game
    closeEmber = Signal()

    def __init__(self, ember, jobs):
        super().__init__(ember)
        self._ember, self.jobs = ember, jobs
        self._busy, self._used, self._titles = "", 0, {}

    def _folder(self):
        return self._ember.setting("backup_folder") or str(saves.default_folder())

    def begin(self):
        """Once a day, if you've turned it on, back up everything shortly after Ember opens."""
        self.jobs.run(backup.weekly, lambda _result, error: error and self._ember.plain(error))
        if tools.path("ludusavi"):
            self._measure()
            if self._ember.setting("backup_daily") and time.time() - storage.read_json(LAST).get("at", 0) > 86400:
                QTimer.singleShot(60_000, lambda: self.backUpAll(quietly=True))

    def _work(self, saying, job, done, quietly=False):
        self._busy = saying
        self.changed.emit()

        def finished(result, error):
            self._busy = ""
            if not error:
                done(result)
            elif not quietly:
                self._ember.message.emit(self._ember.plain(error))
            self.changed.emit()

        self.jobs.run(job, finished)

    def _measure(self):
        def done(size, _error):
            self._used = size or 0
            self.changed.emit()

        self.jobs.run(lambda: saves.used(self._folder()), done)

    # ------------------------------------------------------------ Saves
    @Slot()
    def setUp(self):
        def done(_result):
            self._ember.message.emit("Ready. Your first backup can take a minute or two.")

        self._work("Getting the backup tool", lambda: tools.get("ludusavi"), done)

    @Slot()
    def backUpAll(self, quietly=False):
        def done(result):
            count, changed = result
            storage.write_json(LAST, {"at": int(time.time())})
            if not quietly:
                self._ember.message.emit(f"Backed up {count} games. {changed} had new saves.")
            self._measure()

        self._work("Backing up your saves", lambda: saves.back_up(self._folder()), done, quietly)

    def _title(self, key):
        """What the backup tool calls a game. Looked up once, then remembered until Ember closes."""
        if key not in self._titles:
            game = self._ember.game_by_key(key)
            steam_id = game.id if game.store == "steam" else self._ember.details(key).get("steamId", "")
            self._titles[key] = saves.title(self._folder(), game.name, steam_id)
        return self._titles[key]

    @Slot(str)
    def backUp(self, key, quietly=False):
        def job():
            title = self._title(key)
            if not title:
                raise tools.Trouble("The backup tool doesn't know where this game keeps its saves")
            return saves.back_up(self._folder(), [title])[0]

        def done(count):
            if not quietly:
                self._ember.message.emit("Saves backed up" if count else "No saves found for this game yet")
                self.look(key)
            self._measure()

        if self._ember.game_by_key(key):
            self._work("Backing up saves", job, done, quietly)

    def played(self, key):
        """A game Ember was running has closed."""
        if self._ember.setting("backup_after_playing") and tools.path("ludusavi"):
            self.backUp(key, quietly=True)

    @Slot(str)
    def look(self, key):
        def job():
            title = self._title(key)
            return title, saves.backups(self._folder(), title) if title else []

        def done(result):
            title, copies = result
            self.listed.emit(key, {"known": bool(title), "copies": [
                {"id": copy["id"], "when": _moment(copy["when"])} for copy in copies]})

        if self._ember.game_by_key(key) and tools.path("ludusavi"):
            self._work("Looking for saved copies", job, done)

    @Slot(str, str)
    def restore(self, key, backup_id):
        if self._ember.windows_running(key):
            self._ember.message.emit("Close the game first")
            return

        def done(_result):
            self._ember.message.emit("Old saves put back. The ones they replaced were backed up first.")
            self.look(key)

        self._work("Putting the old saves back", lambda: saves.restore(self._folder(), self._title(key), backup_id), done)

    @Slot(QUrl)
    def setFolder(self, url):
        if self._ember.save_folder("backup_folder", url):
            self._measure()

    @Slot()
    def openFolder(self):
        if Path(self._folder()).is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(self._folder()))
        else:
            self._ember.message.emit("There are no backups yet")

    # ------------------------------------------------------------ Ember's settings
    @Slot(QUrl)
    def saveSettings(self, url):
        def done(path):
            self._ember.message.emit(f"Saved as “{path.name}”")

        self._work("Saving Ember's settings", lambda: backup.save(url.toLocalFile()), done)

    @Slot(QUrl)
    def restoreSettings(self, url):
        def done(_result):
            self._ember.stop_saving()  # so closing doesn't write the old settings back
            self._ember.message.emit("Settings put back. Ember is closing. Open it again to see them.")
            QTimer.singleShot(3500, self.closeEmber)

        self._work("Putting settings back", lambda: backup.restore(url.toLocalFile()), done)

    def _state(self):
        last = storage.read_json(LAST).get("at", 0)
        return {"ready": bool(tools.path("ludusavi")), "busy": self._busy, "folder": self._folder(),
                "used": size_text(self._used) or "nothing yet", "last": when(last).removeprefix("Played ") if last else ""}

    state = Property("QVariantMap", _state, notify=changed)
    copies = Property(QUrl, lambda self: QUrl.fromLocalFile(str(backup.COPIES)), constant=True)


def _moment(text):
    """2026-12-24T16:02:57.06Z as Thu 24 Dec, 16:02, in your own time."""
    try:
        return time.strftime("%a %-d %b, %H:%M", time.localtime(timegm(time.strptime(text[:19], "%Y-%m-%dT%H:%M:%S"))))
    except ValueError:
        return text[:19]
