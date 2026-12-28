"""The artwork picker: chooses pictures from SteamGridDB, its website, or this computer."""

import subprocess
import time
from pathlib import Path

from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot

from ember import art, launch, net, steamgriddb
from ember.library import GameModel

ARMED_FOR = 30 * 60  # the website button works for this long after you open the site from Ember
NAMES = {"cover": "Cover", "hero": "Background", "wide": "Wide picture"}


class Picker(QObject):
    changed = Signal()
    message = Signal(str)
    pictureSaved = Signal(str)  # the game's key

    def __init__(self, ember, background):
        super().__init__(ember)
        self._ember, self._background = ember, background
        self._results = GameModel(self)
        self._ticket = 0  # goes up with every new search, so late replies are ignored
        self._armed_until = 0
        self._set(key="", kind="cover", options=[], site_game=0, status="", page=0, more=False, saving="")

    def _set(self, **values):
        self.__dict__.update(values)
        self.changed.emit()

    def _game(self):
        return self._ember.game_by_key(self.key)

    def _api_key(self):
        return self._ember.api_key("steamgriddb_api_key")

    def _run(self, job, done, urgent=False):
        """Run in the background, dropping the answer if you've moved on since."""
        ticket = self._ticket

        def finish(result, error):
            if ticket == self._ticket:
                done(result, error)

        self._background.run(lambda: job() if ticket == self._ticket else None, finish, urgent)

    # ------------------------------------------------------------ Choosing a game and type
    @Slot(str, str)
    def open(self, key, kind):
        if key == self.key and self.options:
            return self.setKind(kind)
        self._set(key=key, kind=kind if kind in NAMES else "cover", options=[], site_game=0)
        self.refresh()

    @Slot()
    def refresh(self):
        game, api_key = self._game(), self._api_key()
        if game and api_key:
            self._find(lambda: steamgriddb.matches(game, api_key))

    @Slot(str)
    def search(self, text):
        api_key = self._api_key()
        if text.strip() and api_key:
            self._find(lambda: steamgriddb.search(text.strip(), api_key))

    def _find(self, job):
        self._clear("Looking on SteamGridDB…")

        def done(options, error):
            if error or not options:
                self._set(options=[], status=self._explain(error) if error else "No match. Try typing the name above.")
                return
            self._set(options=options)
            self.chooseMatch(options[0]["id"])

        self._run(job, done)

    def _clear(self, status):
        self._ticket += 1
        self._results.show([])
        art.forget_previews()
        self._set(status=status, page=0, more=False)

    @Slot(int)
    def chooseMatch(self, site_game):
        self._set(site_game=site_game)
        self._load_first()

    @Slot(str)
    def setKind(self, kind):
        if kind in NAMES and kind != self.kind:
            self._set(kind=kind)
            self._load_first()

    def _load_first(self):
        if self.site_game:
            self._clear("Loading pictures…")
            self._load(0)

    @Slot()
    def loadMore(self):
        if self.more:
            self._set(more=False)
            self._load(self.page + 1)

    def _load(self, page):
        site_game, kind, api_key = self.site_game, self.kind, self._api_key()

        def done(found, error):
            if error:
                self._set(status=self._explain(error))
                return
            first = len(self._results.rows)
            self._results.show([*self._results.rows, *({**item, "preview": ""} for item in found)])
            nothing = "" if self._results.rows else "Nobody has added one of these for this game yet."
            self._set(status=nothing, page=page, more=len(found) >= 50)
            for row, item in enumerate(found, first):
                self._preview(row, item)

        self._run(lambda: steamgriddb.pictures(site_game, kind, api_key, page), done, urgent=True)

    def _preview(self, row, item):
        def done(code, _error):
            if code:
                self._results.update(row, {**item, "preview": code})

        self._run(lambda: art.preview(net.fetch(item["thumb"], limit=6 * net.MB)), done)

    # ------------------------------------------------------------ Using a picture
    @Slot(str)
    def use(self, picture):
        item = next((row for row in self._results.rows if row["key"] == picture), None)
        if item and not self.saving:
            self._save(self.key, lambda: (self.kind, item["url"]), picture)

    def _save(self, key, find, picture="link"):
        self._set(saving=picture)

        def job():
            kind, url = find()
            art.save(net.fetch(url, limit=art.MAX_FILE, timeout=40), key, kind)
            return kind

        def done(kind, error):
            self._set(saving="")
            self.message.emit(self._explain(error) if error else f"{NAMES[kind]} changed")
            if not error:
                self.pictureSaved.emit(key)

        self._background.run(job, done, urgent=True)

    @Slot(str, QUrl)
    def useFile(self, kind, file):
        """A picture from this computer."""
        try:
            path = Path(file.toLocalFile())
            if path.stat().st_size > art.MAX_FILE:
                raise ValueError("That picture is too big. The limit is 25 MB.")
            art.save(path.read_bytes(), self.key, kind)
        except (OSError, ValueError) as error:
            self.message.emit(str(error) if isinstance(error, ValueError) else "Couldn't read that file")
            return
        self.pictureSaved.emit(self.key)
        self.message.emit(f"{NAMES[kind]} changed")

    @Slot(str)
    def useAutomatic(self, kind):
        """Go back to the picture Ember finds by itself."""
        art.remove_choice(self.key, kind)
        self.pictureSaved.emit(self.key)
        self.message.emit(f"{NAMES[kind]} is automatic again")

    # ------------------------------------------------------------ The website's one-click button
    @Slot()
    def openWebsite(self):
        if self.site_game:
            self._armed_until = time.monotonic() + ARMED_FOR
            launch.start(["xdg-open", f"{steamgriddb.SITE}/game/{int(self.site_game)}"])

    def receive(self, link):
        """A click on the website. Any page can send these links, so check it's expected."""
        if link == steamgriddb.TEST_LINK:
            self.message.emit("The website button is working")
        elif not self.site_game or time.monotonic() > self._armed_until:
            self.message.emit("Open the website from a game's artwork page in Ember first")
        elif self.saving:
            self.message.emit("Still saving the last picture")
        else:
            site_game, api_key = self.site_game, self._api_key()
            self.message.emit("Getting that picture…")
            self._save(self.key, lambda: steamgriddb.picture_from_link(site_game, link, api_key))

    @Slot()
    def setUpWebsite(self):
        """Tell the system that Ember opens SteamGridDB's one-click links."""

        def job():
            subprocess.run(["xdg-mime", "default", "ember-launcher.desktop", "x-scheme-handler/sgdb"],
                           check=True, timeout=20, capture_output=True)
            launch.start(["xdg-open", f"{steamgriddb.SITE}/boop"])

        def done(_result, error):
            self._ember.set_one_click(not error)
            self.message.emit("Couldn't set that up on this system" if error
                              else "Ready. Now turn on the switch on the page that just opened.")

        if self._ember.write_menu_entry():
            self._background.run(job, done, urgent=True)
        else:
            self.message.emit("Couldn't write to your app menu folder")

    @staticmethod
    def _explain(error):
        if isinstance(error, (steamgriddb.SiteError, ValueError)):
            return str(error)
        return "Couldn't reach SteamGridDB. Check your internet connection."

    results = Property(QObject, lambda self: self._results, constant=True)
    game = Property("QVariantMap", lambda self: self._ember.details(self.key), notify=changed)
    state = Property("QVariantMap", lambda self: {
        name: getattr(self, name) for name in ("kind", "options", "site_game", "status", "more", "saving")
    }, notify=changed)
