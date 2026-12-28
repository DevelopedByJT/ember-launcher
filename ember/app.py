"""Connects the engine to the screens, and starts Ember."""

import os
import re
import signal
import sys
import threading
import time
from pathlib import Path

from PySide6.QtCore import (
    Property,
    QFileSystemWatcher,
    QObject,
    QThreadPool,
    QTimer,
    QUrl,
    Signal,
    Slot,
)
from PySide6.QtGui import QDesktopServices, QFont, QFontDatabase, QGuiApplication, QIcon
from PySide6.QtNetwork import (
    QLocalServer,
    QLocalSocket,
    QNetworkAccessManager,
    QNetworkProxy,
)
from PySide6.QtQml import QQmlApplicationEngine, QQmlNetworkAccessManagerFactory
from PySide6.QtQuickControls2 import QQuickStyle

from ember import (
    __version__,
    art,
    feeds,
    info,
    launch,
    proton,
    report,
    secrets,
    sources,
    steam_account,
    storage,
)
from ember.achievements import GAME_ORDERS, ORDERS, Achievements
from ember.downloads import Downloads
from ember.emulators import Emulators
from ember.extras import Extras
from ember.heroic import Heroic
from ember.hub import Hub
from ember.idle import Idle
from ember.library import HIDDEN, GameFilter, GameModel, describe
from ember.nexus import Nexus
from ember.pad import Pad
from ember.picker import Picker
from ember.updates import Updates
from ember.vault import Vault
from ember.windows import WindowsGames

ASSETS = storage.PACKAGE / "assets"
DEFAULTS = {
    "full_screen": False,
    "text_size": 1.0,
    "reduce_motion": False,
    "library_view": "grid",
    "online_info": True,
    "steam_id": "",
    "one_click": False,
    "theme": "ember",
    "page_speed": 1.0,
    "library_speed": 1.0,
    "shop_news": True,
    "quiet_steam": True,
    "achievement_order": "new",
    "achievement_games": "recent",
    "hub": "",
    "windows_folder": "",
    "proton": "",
    "pause_while_playing": True,
    "backup_folder": "",
    "backup_after_playing": True,
    "backup_daily": False,
}
LIMITS = {"text_size": (0.8, 1.4), "page_speed": (0.3, 3.0), "library_speed": (0.3, 3.0)}
ELSEWHERE = ("steam_id", "one_click", "hub", "windows_folder", "backup_folder")  # settings with their own checks
FAVOURITES = "Favourites"  # an ordinary collection that's always there
CHOICES = {
    "theme": ("ember", "ash", "frost", "moss", "violet"),  # colours are in qml/Theme.qml
    "achievement_order": tuple(ORDERS),
    "achievement_games": tuple(GAME_ORDERS),
}
LINK = re.compile(r"sgdb://[\w/.-]{1,100}", re.ASCII)  # from the SteamGridDB website
APP_MENU_FILE = storage.HOME / ".local/share/applications/ember-launcher.desktop"
APP_ENTRY = """[Desktop Entry]
Type=Application
Name=Ember
Comment=All your games in one place
Exec=/usr/bin/env bash {run} %u
Path={folder}
Icon={icon}
Categories=Game;
MimeType=x-scheme-handler/sgdb;
StartupWMClass=ember-launcher
"""


class Background(QObject):
    """Runs slow jobs away from the screen, so Ember never freezes."""

    _finished = Signal(object, object, object)

    def __init__(self, threads):
        super().__init__()
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(threads)
        self._finished.connect(self._deliver)

    def run(self, job, done, urgent=False):
        """Do the job, then call done(result, error) back on the main thread."""

        def work():
            try:
                self._finished.emit(done, job(), None)
            except Exception as error:
                self._finished.emit(done, None, error)

        self.pool.start(work, 1 if urgent else 0)

    @Slot(object, object, object)
    def _deliver(self, done, result, error):
        done(result, error)


class NoInternet(QQmlNetworkAccessManagerFactory):
    """The screens never load anything online themselves. This makes sure they can't (net.py does it all)."""

    def create(self, parent):
        manager = QNetworkAccessManager(parent)
        manager.setProxy(QNetworkProxy(QNetworkProxy.ProxyType.Socks5Proxy, "127.0.0.1", 9))
        return manager


def dictionaries(value):
    """Leaves out anything damaged in a saved file, so it can't stop Ember opening."""
    return {name: entry for name, entry in value.items() if isinstance(entry, dict)}


def plain(error):
    """An error as something a person can act on."""
    if isinstance(error, (steam_account.SteamError, secrets.WalletError, ValueError)):
        return str(error)
    if isinstance(error, OSError):
        return "Couldn't connect. Check your internet connection and try again."
    report.error(error)
    return f"Something went wrong ({type(error).__name__}). Settings > About can copy a problem report."


class Ember(QObject):
    settingsChanged = Signal()
    libraryChanged = Signal()
    keysChanged = Signal()
    busyChanged = Signal()
    message = Signal(str)
    raiseWindow = Signal()
    lookedUp = Signal()

    def __init__(self):
        super().__init__()
        saved = storage.read_json(storage.SETTINGS)
        self._settings = {
            name: saved[name] if type(saved.get(name)) is type(default) else default
            for name, default in DEFAULTS.items()
        }
        self._history = dictionaries(storage.read_json(storage.HISTORY))
        self._info = dictionaries(storage.read_json(storage.INFO))
        self._groups = {str(name): [str(key) for key in keys] for name, keys in
                        storage.read_json(storage.COLLECTIONS).items() if isinstance(keys, list)}
        self._frozen = False
        self.ready = False  # true once the first scan is done
        self._games, self._problems, self._keys = {}, [], {}
        self._launchers, self._waiting = {}, set()
        self._last_start, self._busy = 0.0, ""
        self._cancel_sign_in = threading.Event()

        self._model = GameModel(self)
        self._library = GameFilter(self._model, self)
        self._recent = GameFilter(self._model, self, installed="yes", sort="recent")
        self._jobs, self._lookups = Background(3), Background(1)

        self._save_info = QTimer(self, singleShot=True, interval=2000)
        self._save_info.timeout.connect(lambda: storage.write_json(storage.INFO, self._info))
        self._rescan = QTimer(self, singleShot=True, interval=3000)
        self._rescan.timeout.connect(self.scan)
        self._watcher = QFileSystemWatcher(self)
        self._watcher.directoryChanged.connect(
            lambda: self._rescan.isActive() or self._rescan.start()
        )
        for name, choices in CHOICES.items():
            if self._settings[name] not in choices:
                self._settings[name] = choices[0]
        self._previews = Background(6)
        self._picker = Picker(self, self._previews)
        self._picker.message.connect(self.message)
        self._picker.pictureSaved.connect(self.refresh)
        self._pad = Pad(self)
        self._extras = Extras(self, Background(1))
        self._idle = Idle(self)
        self._achievements = Achievements(self, Background(1), self._previews)
        self._emulators = Emulators(self, self._jobs)
        self._vault = Vault(self, Background(1))
        self._downloads = Downloads(self, Background(1), Background(1), Background(4))
        self._heroic = Heroic(self, self._downloads)
        self._windows = WindowsGames(self, self._jobs)
        self._windows.changed.connect(self._refresh_windows)
        self._nexus, self._updates = Nexus(self, self._jobs), Updates(self, self._jobs)
        self._hub = Hub(self, Background(1), self._previews)
        self._emulators.changed.connect(self._hub.changed)
        self._nexus.changed.connect(self._hub.changed)
        self.libraryChanged.connect(self.lookedUp)
        self._jobs.run(secrets.load_all, self._keys_loaded)
        self.scan()

    # ------------------------------------------------------------ Finding games
    @Slot()
    def scan(self):
        def job():
            games, problems = sources.scan()
            pictures = {game.key: art.find(game) for game in games}
            return games, problems, pictures, launch.launchers(), sources.watched_folders()

        self._jobs.run(job, self._scanned)

    def _scanned(self, result, error):
        if error:
            self.message.emit(plain(error))
            return
        games, self._problems, pictures, self._launchers, folders = result
        self._games = {game.key: game for game in games}
        self._extras.count(games)
        self._model.show([
            self._describe(game, pictures[game.key]) for game in games
        ])
        new = set(folders) - set(self._watcher.directories())
        if new:
            self._watcher.addPaths(sorted(new))
        self.libraryChanged.emit()
        self._heroic.refresh()
        self._extras.activityChanged.emit()
        self._look_up_installed()
        if not self.ready:
            self.ready = True
            names = self.hubs
            self._hub.choose(self._settings["hub"] if self._settings["hub"] in names else names[0])
            self._downloads.begin()
            self._vault.begin()
            self._emulators.refresh()
            self._nexus.begin()
            self._updates.begin()

    def _describe(self, game, pictures):
        groups = [name for name, keys in self._groups.items() if game.key in keys]
        return describe(game, self._history, self._info.get(game.key, {}), pictures, groups,
                        self._windows.is_running(game.key), hidden=HIDDEN in groups,
                        achievements=self._achievements.count(game.key))

    def _refresh_windows(self):
        for key in [key for key, game in self._games.items() if game.ours and game.installed]:
            self.refresh(key)

    def windows_changed(self):
        self._windows.reload()

    def windows_running(self, key):
        return self._windows.is_running(key)

    def refresh(self, key):
        """Redraw one game after its details changed."""
        game = self._games.get(key)
        for number, row in enumerate(self._model.rows):
            if game and row["key"] == key:
                self._model.update(number, self._describe(game, art.find(game)))
                self._picker.changed.emit()

    # Used by the other parts of Ember: artwork, launcher sections, Windows games, downloads and backups.
    model = property(lambda self: self._model)
    vault = property(lambda self: self._vault)
    heroic_import = property(lambda self: self._heroic)
    plain = staticmethod(plain)

    def setting(self, name):
        return self._settings[name]

    def feed_context(self):
        return feeds.Context(list(self._games.values()), dict(self._info))

    def games(self):
        return list(self._games.values())

    def game_by_key(self, key):
        return self._games.get(key)

    def api_key(self, name):
        return self._keys.get(name, "")

    @Slot(str, result="QVariantMap")
    def details(self, key):
        return next((row for row in self._model.rows if row["key"] == key), {})

    def set_one_click(self, ready):
        self._settings["one_click"] = ready
        self._save_settings()

    # ------------------------------------------------------------ Descriptions and artwork
    def _look_up_installed(self):
        for game in self._games.values():
            if game.installed:
                self._look_up(game)

    def _look_up(self, game, urgent=False):
        has_igdb = all(self._keys.get(name) for name in info.IGDB_KEYS)
        record = self._info.get(game.key, {})
        if (
            not self._settings["online_info"]
            or game.key in self._waiting
            or info.is_fresh(record, has_igdb)
        ):
            return
        self._waiting.add(game.key)
        keys = dict(self._keys)

        def job():
            found = info.lookup(game, keys)
            art.download_missing(game, found.pop("links"))
            time.sleep(1.5)  # stay well inside Steam's request limit
            return found

        def done(found, error):
            self._waiting.discard(game.key)
            if found:
                self._info[game.key] = found
                self._save_info.start()
            else:  # keep any older details, and try again next time
                self._info.setdefault(game.key, {"at": 0})
            self.refresh(game.key)
            self.lookedUp.emit()

        self._lookups.run(job, done, urgent)

    @Slot()
    def lookUpAgain(self):
        """Fetch every installed game's details again. The old ones stay until new ones arrive."""
        for record in self._info.values():
            record["at"] = 0
        self._look_up_installed()
        self.message.emit("Looking everything up again. This takes a few seconds per game.")

    def _progress(self):
        games = [game for game in self._games.values() if game.installed]
        done = [self._info.get(game.key, {}) for game in games]
        found = sum(bool(record.get("summary")) for record in done)
        timed = sum(record.get("times_from") == "HowLongToBeat" and any(record["times"]) for record in done)
        waiting = f"     Still looking: {len(self._waiting)}" if self._waiting else ""
        return f"Descriptions: {found} of {len(games)}     HowLongToBeat times: {timed} of {len(games)}{waiting}"

    @Slot(str)
    def selected(self, key):
        if key in self._games:
            self._look_up(self._games[key], urgent=True)
            self._achievements.look_up(self._games[key], urgent=True)

    # ------------------------------------------------------------ Playing
    @Slot(str)
    def play(self, key):
        game = self._games.get(key)
        if not game or time.monotonic() - self._last_start < 4:  # ignore double clicks
            return
        if game.ours and not game.installed and game.store != "windows":
            self._downloads.askInstall.emit(key)
            return
        if game.ours:  # its helper keeps the log and real playtime
            if self._windows.play(game):
                self._last_start = time.monotonic()
                self._remember(key)
            return
        try:
            started = launch.start(launch.command_for(game, self._settings["quiet_steam"]))
        except ValueError as error:
            self.message.emit(plain(error))
            return
        if not started:
            self.message.emit(f"{game.name} couldn't start. Is {sources.STORES[game.store]} installed?")
            return
        self._last_start = time.monotonic()
        if not game.installed:
            self.message.emit(f"Opening Steam to install {game.name}")
            return
        self.message.emit(f"Starting {game.name}")
        self._remember(key)

    def _remember(self, key):
        old = self._history.get(key, {})
        self._history[key] = {"last": int(time.time()), "count": old.get("count", 0) + 1}
        storage.write_json(storage.HISTORY, self._history)
        self.refresh(key)

    @Slot(str)
    def openLauncher(self, name):
        command = self._launchers.get(name)
        if command and launch.start(command):
            self.message.emit(f"Opening {name}")
        else:
            self.message.emit(f"{name} couldn't be opened")

    @Slot(str)
    def openGameFolder(self, key):
        game = self._games.get(key)
        if game and game.folder and Path(game.folder).is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(game.folder))
        else:
            self.message.emit("The game's folder couldn't be found")

    # ------------------------------------------------------------ Launcher sections on Home
    @Slot(str)
    def showHub(self, name):
        if name in self.hubs and name != self._settings["hub"]:
            self._settings["hub"] = name
            self._save_settings()
        self._hub.choose(name)

    @Slot()
    def openProtonTool(self):
        if sources.flatpak_installed(launch.PROTON_TOOL):
            launch.start(["flatpak", "run", launch.PROTON_TOOL])

    # ------------------------------------------------------------ Favourites and collections
    @Slot(str, str, bool)
    def setGroup(self, key, name, on):
        """Put a game in a collection, or take it out. Empty collections disappear."""
        name = " ".join(name.split())[:40]
        if key not in self._games or not name:
            return
        keys = [other for other in self._groups.get(name, []) if other != key] + ([key] if on else [])
        self._groups[name] = keys
        if not keys:
            del self._groups[name]
            if self._library.choices["group"] == name:
                self._library.choose("group", "")
        storage.write_json(storage.COLLECTIONS, self._groups)
        self.refresh(key)
        self.libraryChanged.emit()

    def _group_list(self):
        games = self._games
        return [{"name": name, "count": sum(key in games for key in self._groups[name])}
                for name in sorted(self._groups, key=lambda n: (n == HIDDEN, n != FAVOURITES, n.casefold()))
                ]

    # ------------------------------------------------------------ Settings
    @Slot(str, "QVariant")
    def setSetting(self, name, value):
        default = DEFAULTS.get(name)
        if (default is None or name in ELSEWHERE
                or (name in CHOICES and value not in CHOICES[name])
                or (name == "proton" and value and value not in proton.versions())):
            return
        value = type(default)(value)
        if name in LIMITS:
            low, high = LIMITS[name]
            value = min(high, max(low, value))
        self._settings[name] = value
        self._save_settings()
        if name == "shop_news":
            self._hub.load()
        if name == "online_info":
            self._look_up_installed()
        if name == "theme":
            self.dress()
        if name.startswith("achievement_"):
            self._achievements.sort()

    def dress(self):
        """Match the icon in the taskbar and app menu to your colours."""
        QGuiApplication.setWindowIcon(QIcon(str(self._logo())))
        if APP_MENU_FILE.is_file():
            self.write_menu_entry()  # keeps the folder up to date too

    def _logo(self):
        return ASSETS / f"logo/{self._settings['theme']}.svg"

    @Slot(QUrl)
    def setWindowsFolder(self, url):
        """Where new games go. Games you already have stay where they are."""
        self.save_folder("windows_folder", url)

    def save_folder(self, name, url):
        folder = url.toLocalFile()
        if not (Path(folder).is_absolute() and os.access(folder, os.W_OK)):
            self.message.emit("Ember can't write to that folder. Choose another.")
            return False
        self._settings[name] = folder
        self._save_settings()
        return True

    def stop_saving(self):
        """Old settings have just been put back, so leave the files alone until Ember restarts."""
        self._frozen = True

    def _save_settings(self):
        if not self._frozen:
            storage.write_json(storage.SETTINGS, self._settings)
        self.settingsChanged.emit()

    def set_busy(self, text):
        self._busy = text
        self.busyChanged.emit()

    def _keys_loaded(self, keys, _error):
        self._keys = keys or {}
        self.keysChanged.emit()
        self._look_up_installed()

    @Slot("QVariantMap")
    def saveKeys(self, values):
        """Save any filled-in keys to KDE Wallet. Blank boxes are left as they were."""
        values = {name: str(value).strip() for name, value in values.items() if str(value).strip()}

        def job():
            for name, value in values.items():
                secrets.save(name, value)
            return secrets.load_all()

        def done(keys, error):
            self.set_busy("")
            if error:
                self.message.emit(f"Not saved. {plain(error)}")
                return
            info.forget_igdb_login()
            self._keys_loaded(keys, None)
            self.message.emit("Saved in KDE Wallet")
            self._picker.refresh()
            if "steam_api_key" in values and self._settings["steam_id"]:
                self.refreshSteam()

        if values:
            self.set_busy("Saving. KDE Wallet may ask for your password.")
            self._jobs.run(job, done)

    # ------------------------------------------------------------ Steam account
    @Slot()
    def connectSteam(self):
        self._cancel_sign_in.clear()
        self.set_busy("Waiting for you to sign in, in your web browser")

        def job():
            return steam_account.sign_in(lambda url: launch.start(["xdg-open", url]), self._cancel_sign_in)

        def done(steam_id, error):
            self.set_busy("")
            if error:
                self.message.emit(plain(error))
                return
            self._settings["steam_id"] = steam_id
            self._save_settings()
            self.refreshSteam()

        self._jobs.run(job, done)

    @Slot()
    def cancelSignIn(self):
        self._cancel_sign_in.set()

    @Slot()
    def refreshSteam(self):
        steam_id, key = self._settings["steam_id"], self._keys.get("steam_api_key", "")

        def done(games, error):
            self.set_busy("")
            if error:
                self.message.emit(plain(error))
                return
            storage.write_json(storage.STEAM_LIBRARY, games)
            self.message.emit(f"Found {len(games)} games on your Steam account")
            self.scan()

        self.set_busy("Getting your Steam games")
        self._jobs.run(lambda: steam_account.owned_games(steam_id, key), done)

    @Slot()
    def disconnectSteam(self):
        self._settings["steam_id"] = ""
        self._save_settings()
        storage.write_json(storage.STEAM_LIBRARY, [])
        self.message.emit("Signed out of Steam. Installed games stay installed.")
        self.scan()

    # ------------------------------------------------------------ One-off jobs
    def write_menu_entry(self):
        folder = storage.PACKAGE.parent
        if not str(folder).isprintable():
            return False
        # The rules for app menu files: quote the special characters, then double every \\ and %.
        run = '"' + re.sub(r'(["`$\\])', r"\\\1", f"{folder}/run.sh").replace("\\", "\\\\").replace("%", "%%") + '"'
        entry = APP_ENTRY.format(folder=folder, run=run, icon=self._logo()).encode()
        try:
            if not APP_MENU_FILE.is_file() or APP_MENU_FILE.read_bytes() != entry:
                storage.write_bytes(APP_MENU_FILE, entry)
        except OSError:
            return False
        return True

    @Slot()
    def copyReport(self):
        QGuiApplication.clipboard().setText(report.write(self))
        self.message.emit("Copied. Paste it into the chat with Claude.")

    @Slot()
    def addToAppMenu(self):
        added = self.write_menu_entry()
        self.message.emit("Added. Search for Ember in your app menu." if added
                          else "Couldn't write to your app menu folder")

    def _store_counts(self):
        rows = [row for row in self._model.rows if not row["hidden"]]
        counts = {store: sum(row["store"] == store for row in rows) for store in sources.STORES}
        return [{"id": s, "name": sources.STORES[s], "count": n} for s, n in counts.items() if n or s in ("windows", "emulated")]

    @property
    def hubs(self):
        return [*self._launchers, "Windows", "Emulators"]

    def close(self):
        self._cancel_sign_in.set()
        self._downloads.close()
        if self._save_info.isActive():
            storage.write_json(storage.INFO, self._info)
        workers = (self._jobs, self._lookups, self._previews, self._hub.jobs, self._extras.jobs, self._achievements.jobs,
                   self._downloads.jobs, self._downloads.transfers)
        for worker in workers:
            worker.pool.clear()
        return all([worker.pool.waitForDone(1500) for worker in workers])

    picker = Property(QObject, lambda self: self._picker, constant=True)
    library = Property(QObject, lambda self: self._library, constant=True)
    recent = Property(QObject, lambda self: self._recent, constant=True)
    hub = Property(QObject, lambda self: self._hub, constant=True)
    windows = Property(QObject, lambda self: self._windows, constant=True)
    downloads = Property(QObject, lambda self: self._downloads, constant=True)
    heroic = Property(QObject, lambda self: self._heroic, constant=True)
    nexus = Property(QObject, lambda self: self._nexus, constant=True)
    updates = Property(QObject, lambda self: self._updates, constant=True)
    backups = Property(QObject, lambda self: self._vault, constant=True)
    pad = Property(QObject, lambda self: self._pad, constant=True)
    extras = Property(QObject, lambda self: self._extras, constant=True)
    idle = Property(QObject, lambda self: self._idle, constant=True)
    achievements = Property(QObject, lambda self: self._achievements, constant=True)
    emulators = Property(QObject, lambda self: self._emulators, constant=True)
    collections = Property("QVariantList", _group_list, notify=libraryChanged)
    hasProtonTool = Property(bool, lambda self: sources.flatpak_installed(launch.PROTON_TOOL), constant=True)
    settings = Property("QVariantMap", lambda self: self._settings, notify=settingsChanged)
    stores = Property("QVariantList", _store_counts, notify=libraryChanged)
    launchers = Property("QVariantList", lambda self: self.hubs, notify=libraryChanged)
    problems = Property("QVariantList", lambda self: self._problems, notify=libraryChanged)
    total = Property(int, lambda self: sum(not row["hidden"] for row in self._model.rows), notify=libraryChanged)
    # Only whether each key is saved. The keys themselves never reach the screens.
    savedKeys = Property("QVariantList", lambda self: [n for n, v in self._keys.items() if v], notify=keysChanged)
    progress = Property(str, _progress, notify=lookedUp)
    busy = Property(str, lambda self: self._busy, notify=busyChanged)
    version = Property(str, lambda self: __version__, constant=True)


def already_running(name, link):
    """If Ember is open, bring it to the front and pass on any website link."""
    socket = QLocalSocket()
    socket.connectToServer(name)
    if not socket.waitForConnected(300):
        return False
    socket.write(link.encode() + b"\n")
    socket.waitForBytesWritten(1000)
    socket.disconnectFromServer()
    return True


def website_link(words):
    """The SteamGridDB link Ember was started with, if any. Everything else is ignored."""
    return next((word for word in words if LINK.fullmatch(word)), "")


def listen(server, ember):
    """Hear from a second copy of Ember, started by the app menu or a website link."""

    def arrived():
        socket = server.nextPendingConnection()

        def read():
            if socket.canReadLine():
                link = bytes(socket.readLine(300)).decode("ascii", "ignore").strip()
                if website_link([link]):
                    ember.picker.receive(link)

        socket.readyRead.connect(read)
        socket.disconnected.connect(socket.deleteLater)
        ember.raiseWindow.emit()
        read()

    server.newConnection.connect(arrived)


def main():
    if os.geteuid() == 0 and not os.environ.get("EMBER_TESTING"):
        print("Please run Ember as your normal user, not with sudo.")
        return 1
    QQuickStyle.setStyle("Basic")
    app = QGuiApplication(sys.argv)
    app.setApplicationName("Ember")
    app.setDesktopFileName("ember-launcher")
    signal.signal(signal.SIGINT, signal.SIG_DFL)

    private = Path(os.environ.get("XDG_RUNTIME_DIR", ""))  # a folder only you can use, unlike /tmp
    lock = str(private / "ember-launcher") if private.is_absolute() and private.is_dir() else f"ember-launcher-{os.getuid()}"
    link = website_link(sys.argv[1:])
    if already_running(lock, link):
        return 0
    QLocalServer.removeServer(lock)
    server = QLocalServer()
    server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
    server.listen(lock)

    for font in sorted((ASSETS / "fonts").glob("*.ttf")):
        QFontDatabase.addApplicationFont(str(font))
    app.setFont(QFont("Inter"))

    storage.lock_down()
    report.listen()
    ember = Ember()
    ember.dress()
    listen(server, ember)
    if link:
        QTimer.singleShot(1500, lambda: ember.picker.receive(link))
    engine = QQmlApplicationEngine()
    no_internet = NoInternet()  # kept in a name, because the engine doesn't own it
    engine.setNetworkAccessManagerFactory(no_internet)
    engine.addImageProvider("art", art.ArtProvider())
    engine.rootContext().setContextProperty("ember", ember)
    ember.backups.closeEmber.connect(app.quit)
    engine.load(QUrl.fromLocalFile(str(storage.PACKAGE / "qml/Main.qml")))
    if not engine.rootObjects():
        return 1
    ember.idle.watch(engine.rootObjects()[0])
    code = app.exec()
    finished = ember.close()
    del engine
    if not finished:
        os._exit(code)  # a slow website is still replying: don't keep you waiting
    return code
