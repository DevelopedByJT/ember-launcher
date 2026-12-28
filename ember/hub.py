"""Fills the launcher sections on Home, in the background."""

import time

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

from ember import art, feeds, launch, net, report, storage
from ember.library import GameFilter, GameModel

SAVED = storage.CACHE / "home.json"
FRESH = 2 * 3600
TROUBLE = (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError, net.Blocked)


class Hub(QObject):
    changed = Signal()
    picturesChanged = Signal()

    def __init__(self, ember, jobs, pictures):
        super().__init__(ember)
        self._ember, self.jobs, self._loader = ember, jobs, pictures
        self._name, self._loading, self._problem = "", set(), ""
        self._sections = GameModel(self)
        self._games = GameFilter(ember.model, self, sort="recent")
        self._saved = storage.read_json(SAVED)
        self._pictures, self._asked = {}, set()
        self._share = QTimer(self, singleShot=True, interval=100)  # tell the screen in batches
        self._share.timeout.connect(self.picturesChanged)
        self._loader.run(art.forget_old_pictures, lambda *_: None)

    @Slot(str)
    def choose(self, name):
        if name not in feeds.HUBS:
            return
        self._name = name
        for choice, value in feeds.HUBS[name]["games"].items():
            self._games.choose(choice, value)
        self._show(self._saved.get(name, {}).get("sections") or [])
        self.changed.emit()
        self.load()

    @Slot()
    def refresh(self):
        self._saved.pop(self._name, None)
        self.load()

    def load(self):
        """Fetch this launcher's parts one after another, showing each as it arrives."""
        name, online = self._name, self._ember.setting("shop_news")
        saved = self._saved.get(name, {})
        if (not name or not self._ember.ready or name in self._loading
                or (saved.get("online") == online and time.time() - saved.get("at", 0) < FRESH)):
            return
        context = self._ember.feed_context()
        parts, found, failed = feeds.HUBS[name]["parts"], [], []
        quietly = bool(saved.get("sections"))  # keep the old ones up until all the new ones are here
        self._loading.add(name)
        self._problem = ""

        def fetch(number):
            if number == len(parts):
                self._loading.discard(name)
                if failed and quietly:
                    pass  # yesterday's page is better than half a page
                elif found:
                    self._saved[name] = {"at": 0 if failed else time.time(), "online": online, "sections": found}
                    storage.write_json(SAVED, self._saved)
                    self._show(found, name)
                if failed and name == self._name:
                    self._problem = "Part of this page couldn't be reached. Check your connection and try again."
                self.changed.emit()
                return
            part = parts[number]
            if not online and not getattr(part, "offline", False):
                fetch(number + 1)
                return

            def done(sections, error):
                if isinstance(error, TROUBLE):
                    failed.append(error)
                elif error:
                    failed.append(error)
                    report.error(error, f"{name} section")
                found.extend(s for s in sections or [] if s["cards"] or s["kind"] == "games")
                if not quietly:
                    self._show(found, name)
                fetch(number + 1)

            self.jobs.run(lambda: part(context), done)

        fetch(0)
        self.changed.emit()

    def _show(self, sections, name=None):
        if name not in (None, self._name):
            return  # you've already moved on to another launcher
        self._sections.show([dict(section) for section in sections])
        for section in sections:
            for entry in section["cards"]:
                self._fetch_picture(entry["image"])

    def _fetch_picture(self, url):
        if not url or url in self._asked:
            return
        self._asked.add(url)

        def done(code, _error):
            if code:
                self._pictures[url] = code
                self._share.isActive() or self._share.start()
            else:
                self._asked.discard(url)  # try again next time

        self._loader.run(lambda: art.remember(url), done)

    @Slot(str)
    def open(self, link):
        """Open a shop page. launch.page only accepts the kinds of link feeds.py makes."""
        try:
            opened = launch.start(launch.page(link))
        except ValueError:
            opened = False
        if not opened:
            self._ember.message.emit("That page couldn't be opened")

    def _state(self):
        hub = feeds.HUBS.get(self._name, {})
        pages = [*hub.get("pages", ()), *(self._ember.emulators.installed if self._name == "Emulators" else ()),
                 *(self._ember.nexus.pages() if self._name == "Nexus" else ())]
        return {
            "name": self._name,
            "about": hub.get("about", ""),
            "pages": [{"label": label, "link": link} for label, link in pages],
            "loading": self._name in self._loading and not self._sections.rows,
            "problem": self._problem,
        }

    state = Property("QVariantMap", _state, notify=changed)
    sections = Property(QObject, lambda self: self._sections, constant=True)
    games = Property(QObject, lambda self: self._games, constant=True)
    pictures = Property("QVariantMap", lambda self: self._pictures, notify=picturesChanged)
