"""Starts games and launchers.

Commands are built here from a store name and a checked game ID. They are never
read from a file, and never pass through a shell.
"""

import contextlib
import re
import shlex
import shutil
import sys
from pathlib import Path

from PySide6.QtCore import QProcess, QProcessEnvironment

from ember import emulators, storage
from ember.sources import (
    HOME,
    OLD_NEXUS,
    STORES,
    _desktop_entry,
    flatpak_installed,
    nexus_games,
    slot,
)

HEROIC_APP = "com.heroicgameslauncher.hgl"
LUTRIS_APP = "net.lutris.Lutris"
# Where Nexus' own installer puts the newer kind.
NEXUS_INSTALLS = [HOME / ".local/opt/nexus-launcher", HOME / ".nexus-appimage/nexus-launcher"]
PROTON_TOOL = "net.davidotek.pupgui2"
HEROIC_RUNNERS = {"epic": "legendary", "gog": "gog", "amazon": "nile", "sideload": "sideload"}


# The only web and Steam pages Ember will open from Home.
PAGES = [re.compile(pattern, re.ASCII) for pattern in (
    r"steam://(store/\d{1,10}|open/(downloads|friends|games))",
    r"https://store\.steampowered\.com/((app|news/app)/\d{1,10})?",
    r"https://store\.epicgames\.com/en-US/(p/[\w-]{3,150}|free-games)?",
    r"https://www\.gog\.com/en/(game/\w{1,120})?",
    r"https://www\.xbox\.com/en-GB/(games/store/[a-z0-9-]{1,100}/[0-9A-Z]{12}|xbox-game-pass/pc-game-pass)",
    r"https://github\.com/DevelopedByJT/ember-launcher/releases/tag/v\d{1,3}\.\d{1,3}\.\d{1,3}",
    r"https://github\.com/domsvoboda/nexus-launcher/releases/tag/native-v\d{1,3}\.\d{1,3}\.\d{1,3}",
    r"https://lutris\.net/games(\?q=[\w.+-]{1,60})?",
    r"https://www\.protondb\.com/app/\d{1,10}",
)]


def page(link):
    """The command that opens a page or an emulator, if it's one Ember knows."""
    kind, _, name = link.partition(":")
    if name in emulators.EMULATORS and (kind == "open" or kind == "get" and emulators.EMULATORS[name].flatpak):  # "get" shows it in your app store
        opener = emulators.program(name) if kind == "open" else ["xdg-open", f"appstream://{emulators.EMULATORS[name].flatpak}"]
        return _need(opener, emulators.EMULATORS[name].name)
    if not any(pattern.fullmatch(link) for pattern in PAGES):
        raise ValueError("Ember doesn't open that kind of link")
    if link.startswith("https://store.steampowered.com/") and shutil.which("steam"):
        link = f"steam://openurl/{link}"  # in the Steam app, not your web browser
    return ["steam" if link.startswith("steam:") else "xdg-open", link]


def helper(task, game_id, extra=""):
    """The command for runner.py, which runs a Windows game and keeps its log and playtime."""
    return [sys.executable, "-m", "ember.runner", task, game_id, *([extra] if extra else [])]


def _app(program, flatpak_id):
    """The command for a launcher, whether it's a normal app or a Flatpak."""
    if flatpak_installed(flatpak_id):
        return ["flatpak", "run", flatpak_id]
    return [program] if shutil.which(program) else None


def _steam_is_open():
    """Steam keeps its process number in a file while it's running."""
    with contextlib.suppress(OSError, ValueError):
        process = int((HOME / ".steam/steam.pid").read_text())
        return Path(f"/proc/{process}/comm").read_text().strip() == "steam"
    return False


def command_for(game, quietly=False):
    """The command that plays a game, or installs it if it isn't installed."""
    if game.store == "steam":
        if not game.installed:
            return ["steam", f"steam://install/{game.id}"]
        # "-silent" keeps Steam's own window shut. It only works when Steam is just starting.
        return ["steam", *(["-silent"] if quietly and not _steam_is_open() else []), f"steam://rungameid/{game.id}"]
    if not game.installed:
        raise ValueError(f"Sign in to {STORES[game.store]} in Settings > Stores to install this from Ember")
    if game.ours or game.store == "windows":
        return helper("play", game.id if game.store == "windows" else slot(game.key))
    if game.store == "emulated":
        emulators.command(game.id)  # says what's missing, if anything is
        return helper("emulate", game.id)
    if game.store == "nexus":
        root = nexus_games().get(game.id, (OLD_NEXUS,))[0]
        newer = nexus_app(newer=True)
        if root == OLD_NEXUS and newer:  # you've moved to the newer Nexus, so never start the older one
            raise ValueError("This game is still in the old Nexus. In the new one, choose Settings > Advanced > Import saved data.")
        script = root / "shortcuts/launch-game"
        if script.is_file():
            return ["/bin/sh", str(script), game.id]
        if root == OLD_NEXUS:
            raise ValueError("Open Nexus once, then try again")
        return [*_need(newer, "The newer Nexus"), "--launch-game", game.id]
    if game.store == "lutris":
        return _need(_app("lutris", LUTRIS_APP), "Lutris") + [f"lutris:rungameid/{game.id}"]
    link = f"heroic://launch?appName={game.id}&runner={HEROIC_RUNNERS[game.store]}"
    return _need(_app("heroic", HEROIC_APP), "Heroic") + ["--no-gui", link]


def _need(command, name):
    if not command:
        raise ValueError(f"{name} isn't installed")
    return command


def nexus_app(newer=False):
    """The command that opens Nexus. The kind before the rewrite is only used if it's all there is."""
    found = [[str(file)] for folder in NEXUS_INSTALLS for file in sorted(folder.glob("Nexus-*.AppImage"))]
    for folder in (HOME / ".local/share/applications", Path("/usr/share/applications")):
        for path in sorted(folder.glob("*.desktop")):
            entry = _desktop_entry(path)
            if "nexus launcher" in entry.get("Name", "").lower():
                with contextlib.suppress(ValueError):
                    found.append([part for part in shlex.split(entry.get("Exec", "")) if not part.startswith("%")])
    # The older kind's file is called Nexus-Launcher or Xodus-Nexus, the newer one's Nexus-x86_64.
    new = [command for command in found if command and not re.search(r"nexus-launcher-|xodus", Path(command[0]).name.lower())]
    return next(iter(new or ([] if newer else [command for command in found if command])), None)


def launchers():
    """The launchers installed on this computer, as {name: command}."""
    found = {
        "Steam": ["steam"] if shutil.which("steam") else None,
        "Heroic": _app("heroic", HEROIC_APP),
        "Lutris": _app("lutris", LUTRIS_APP),
        "Nexus": nexus_app(),
    }
    return {name: command for name, command in found.items() if command}


def start(command):
    """Start a program that keeps running even if Ember is closed."""
    process = QProcess()
    process.setProgram(command[0])
    process.setArguments(command[1:])
    if command[0] == sys.executable:  # only Ember's own helper needs Ember's folder
        process.setWorkingDirectory(str(storage.PACKAGE.parent))
    # Ember's own Python and Qt settings must not leak into games.
    environment = QProcessEnvironment.systemEnvironment()
    for name in ("LD_LIBRARY_PATH", "PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV",
                 "QT_PLUGIN_PATH", "QT_QUICK_CONTROLS_STYLE"):
        environment.remove(name)
    process.setProcessEnvironment(environment)
    process.setStandardInputFile(QProcess.nullDevice())
    process.setStandardOutputFile(QProcess.nullDevice())
    process.setStandardErrorFile(QProcess.nullDevice())
    started = process.startDetached()
    return started[0] if isinstance(started, tuple) else started
