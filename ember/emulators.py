"""Games from other consoles, played with the emulators installed on this computer.

You choose a folder of games for each console. Ember only reads those folders. It never
comes with games, or with the console's own files (BIOS) that some emulators need.
"""

import hashlib
import os
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices

from ember import storage
from ember.sources import HOME, flatpak_installed, number

FOLDERS = storage.DATA / "emulators.json"
APP_FOLDERS = (HOME / "Applications", HOME / ".local/bin", HOME / "Games")
MOST = 5000  # games per console


@dataclass(frozen=True)
class Emulator:
    name: str
    flatpak: str  # its name in the app store, if it's there
    programs: tuple  # what it's called when it's installed as a normal app, or as an AppImage
    options: tuple  # start full screen, and close when the game ends. {file} is the game
    home: str = ""  # where the real one comes from, if the app store doesn't have it


EMULATORS = {
    "retroarch": Emulator("RetroArch", "org.libretro.RetroArch", ("retroarch",), ("-f", "-L", "{core}", "{file}")),
    "dolphin": Emulator("Dolphin", "org.DolphinEmu.dolphin-emu", ("dolphin-emu",), ("-b", "-e", "{file}")),
    "pcsx2": Emulator("PCSX2", "net.pcsx2.PCSX2", ("pcsx2-qt", "pcsx2"), ("-fullscreen", "-batch", "--", "{file}")),
    "duckstation": Emulator("DuckStation", "org.duckstation.DuckStation", ("duckstation-qt", "duckstation"),
                            ("-fullscreen", "-batch", "--", "{file}")),
    "ppsspp": Emulator("PPSSPP", "org.ppsspp.PPSSPP", ("PPSSPPSDL", "PPSSPPQt", "ppsspp"), ("--fullscreen", "{file}")),
    "rpcs3": Emulator("RPCS3", "net.rpcs3.RPCS3", ("rpcs3",), ("--no-gui", "{file}")),
    "cemu": Emulator("Cemu", "info.cemu.Cemu", ("cemu",), ("-f", "-g", "{file}")),
    "melonds": Emulator("melonDS", "net.kuribo64.melonDS", ("melonDS",), ("-f", "{file}")),
    "mgba": Emulator("mGBA", "io.mgba.mGBA", ("mgba-qt", "mgba"), ("-f", "{file}")),
    "azahar": Emulator("Azahar", "org.azahar_emu.Azahar", ("azahar",), ("-f", "{file}")),
    "flycast": Emulator("Flycast", "org.flycast.Flycast", ("flycast",), ("-config", "window:fullscreen=yes", "{file}")),
    "xemu": Emulator("xemu", "app.xemu.xemu", ("xemu",), ("-full-screen", "-dvd_path", "{file}")),
    "eden": Emulator("Eden", "dev.eden_emu.eden", ("eden",), ("-f", "-g", "{file}")),
    "ryubing": Emulator("Ryubing", "io.github.ryubing.Ryujinx", ("ryujinx", "Ryujinx"), ("--fullscreen", "{file}")),
    "lichii": Emulator("Lichii", "", ("lichii",), ("-f", "-g", "{file}"), "zortos293/Lichii"),
    "eglantine": Emulator("Eglantine", "", ("eglantine",), ("-f", "-g", "{file}"), "Eglantine-Community/Eglantine"),
}


@dataclass(frozen=True)
class Console:
    name: str
    folders: str  # what its folder is usually called, so a sorted collection is recognised
    files: str  # the kinds of file its games come in
    players: tuple  # the emulators that play it, best first
    cores: str = ""  # RetroArch's own parts for it, best first
    part: str = ""  # what the best part is called in RetroArch's own list
    bios: str = ""  # the console's own start-up file, if it can't play without one
    note: str = ""  # anything else it needs


CONSOLES = {
    "ps1": Console("PlayStation", "ps1 psx playstation", "m3u cue chd pbp iso", ("duckstation", "retroarch"),
                   "mednafen_psx_hw swanstation pcsx_rearmed", "Sony - PlayStation (Beetle PSX HW)",
                   "scph5502.bin for European games, scph5501.bin for American or scph5500.bin for Japanese"),
    "ps2": Console("PlayStation 2", "ps2 playstation2", "iso chd cso zso", ("pcsx2",), bios="any version from your console"),
    "ps3": Console("PlayStation 3", "ps3 playstation3", "ps3 iso", ("rpcs3",),
                   note="The PlayStation 3's system software. It's free from PlayStation's website: search there for "
                        "\"PS3 system software\" and download PS3UPDAT.PUP. In RPCS3, choose File, then Install Firmware."),
    "psp": Console("PSP", "psp", "iso cso chd pbp", ("ppsspp", "retroarch"), "ppsspp"),
    "nes": Console("NES", "nes famicom", "nes unf fds zip 7z", ("retroarch",), "mesen nestopia fceumm",
                   "Nintendo - NES / Famicom (Mesen)"),
    "snes": Console("SNES", "snes sfc superfamicom", "sfc smc zip 7z", ("retroarch",), "snes9x bsnes",
                    "Nintendo - SNES / SFC (Snes9x)"),
    "n64": Console("Nintendo 64", "n64", "z64 n64 v64 zip 7z", ("retroarch",), "mupen64plus_next parallel_n64",
                   "Nintendo - Nintendo 64 (Mupen64Plus-Next)"),
    "gc": Console("GameCube", "gc gamecube ngc", "rvz iso gcm ciso gcz", ("dolphin",)),
    "wii": Console("Wii", "wii", "rvz wbfs iso wad ciso", ("dolphin",)),
    "wiiu": Console("Wii U", "wiiu", "wua wud wux", ("cemu",),
                    note="Games ending in .wua need nothing. Games ending in .wud or .wux each need their own key, in Cemu's keys.txt file."),
    "gb": Console("Game Boy", "gb gbc gameboy gameboycolor", "gb gbc zip 7z", ("mgba", "retroarch"), "gambatte sameboy mgba"),
    "gba": Console("Game Boy Advance", "gba gameboyadvance", "gba zip 7z", ("mgba", "retroarch"), "mgba vba_next"),
    "nds": Console("Nintendo DS", "nds ds", "nds zip", ("melonds", "retroarch"), "melondsds melonds desmume"),
    "3ds": Console("Nintendo 3DS", "n3ds 3ds", "3ds cci cxi", ("azahar",),
                   note="Azahar only opens decrypted games. If a game shows an error, that's the most likely reason."),
    "switch": Console("Nintendo Switch", "switch nintendoswitch ns", "xci nsp nro", ("eden", "ryubing"),
                      note="The Switch's own system software (firmware) and keys, copied from your own console. The emulator asks for them "
                           "the first time you open it."),
    "switch2": Console("Nintendo Switch 2", "switch2 nintendoswitch2 ns2", "xci nsp", ("lichii", "eglantine"),
                       note="The Switch 2's own system software (firmware) and keys, copied from your own console. These emulators are "
                            "brand new, so expect missing graphics and slow games."),
    "megadrive": Console("Mega Drive", "megadrive genesis md", "md gen smd zip 7z", ("retroarch",), "genesis_plus_gx picodrive",
                         "Sega - MS/GG/MD/CD (Genesis Plus GX)"),
    "mastersystem": Console("Master System", "mastersystem sms", "sms zip 7z", ("retroarch",), "genesis_plus_gx picodrive",
                            "Sega - MS/GG/MD/CD (Genesis Plus GX)"),
    "saturn": Console("Saturn", "saturn", "m3u cue chd", ("retroarch",), "mednafen_saturn yabasanshiro",
                      "Sega - Saturn (Beetle Saturn)", "mpr-17933.bin for European and American games, or sega_101.bin for Japanese"),
    "dreamcast": Console("Dreamcast", "dreamcast dc", "m3u gdi chd cdi cue", ("flycast", "retroarch"), "flycast"),
    "xbox": Console("Xbox", "xbox", "iso", ("xemu",),
                    note="Three files that every Xbox has: its boot ROM (MCPX), its BIOS and a hard disk image. "
                         "Copy the first two from your own console, then choose all three in xemu's settings."),
}


# ---------------------------------------------------------------- Finding emulators
def _appimage(programs):
    for folder in APP_FOLDERS:
        for file in sorted(folder.glob("*.[Aa]pp[Ii]mage"), reverse=True):  # newest version first
            if file.name.lower().startswith(tuple(name.lower() for name in programs)) and os.access(file, os.X_OK):
                return str(file)
    return ""


def program(name):
    """How to open an emulator: as a normal app, a Flatpak or an AppImage. None if it isn't here."""
    emulator = EMULATORS[name]
    found = next(filter(None, map(shutil.which, emulator.programs)), None)
    if found:
        return [found]
    if emulator.flatpak and flatpak_installed(emulator.flatpak):
        return ["flatpak", "run", emulator.flatpak]
    appimage = _appimage(emulator.programs)
    return [appimage] if appimage else None


def core(console):
    """The RetroArch part that plays a console, if it's been downloaded in RetroArch."""
    folders = (HOME / ".var/app/org.libretro.RetroArch/config/retroarch/cores", HOME / ".config/retroarch/cores",
               Path("/usr/lib/x86_64-linux-gnu/libretro"), Path("/usr/lib/libretro"))
    for name in CONSOLES[console].cores.split():
        for folder in folders:
            if (folder / f"{name}_libretro.so").is_file():
                return str(folder / f"{name}_libretro.so")
    return ""


def players(console):
    """The installed emulators that can play a console, best first."""
    return [name for name in CONSOLES[console].players if program(name) and (name != "retroarch" or core(console))]


# ---------------------------------------------------------------- Finding games
def load():
    """Your choices: {console: {"folder", "player"}}, leaving out anything that doesn't look right."""
    return {name: {"folder": str(saved["folder"]), "player": str(saved.get("player") or "")}
            for name, saved in storage.read_json(FOLDERS).items()
            if name in CONSOLES and isinstance(saved, dict) and Path(str(saved.get("folder"))).is_absolute()}


def title(file):
    """A tidy name: "Legend of Zelda, The (Europe) (Rev 1)" becomes "The Legend of Zelda"."""
    name = re.sub(r"\s*[(\[][^)\]]*[)\]]", "", file).replace("_", " ").strip()
    name = re.sub(r"^(.+?), (The|A|An)\b(.*)$", r"\2 \1\3", name)
    return re.sub(r"\s+", " ", name.replace(" - ", ": ", 1)).strip() or file


def _files(console, folder):
    """Every game in a folder, once each: not its separate tracks, or a second disc."""
    wanted = CONSOLES[console].files.split()
    if console == "ps3":  # these are often folders, with the game's program deep inside
        for start in folder.glob("**/PS3_GAME/USRDIR/EBOOT.BIN"):
            yield start.parents[2].name, start
    files = [file for file in folder.rglob("*") if file.suffix.lower()[1:] in wanted and file.is_file()]
    lists = {title(file.stem) for file in files if file.suffix.lower() == ".m3u"}  # one file for a game with several discs
    for file in files:
        if not file.name.isprintable():
            continue  # a damaged name
        serial = re.search(r"\[([0-9A-F]{16})\]", file.name, re.IGNORECASE)
        if serial and not serial[1].endswith("000"):
            continue  # a Switch update or add-on, not a game
        disc = re.search(r"\((?:disc|disk|cd) ?(\d)", file.name, re.IGNORECASE)
        if file.suffix.lower() == ".m3u" or not disc or (disc[1] == "1" and title(file.stem) not in lists):
            yield file.stem, file


def files():
    """Every game: {id: (console, name, file)}."""
    found = {}
    for console, saved in load().items():
        folder = Path(saved["folder"])
        for name, file in sorted(_files(console, folder))[:MOST] if folder.is_dir() else ():
            found[hashlib.sha256(f"{console}/{file}".encode("utf-8", "replace")).hexdigest()[:12]] = (console, title(name), file)
    return found


def games():
    for game_id, (console, name, file) in files().items():
        played = storage.read_json(storage.PLAYED / f"emulated-{game_id}.json")
        yield dict(store="emulated", id=game_id, name=name, size=file.stat().st_size, folder=str(file.parent),
                   minutes=number(played.get("minutes")), last_played=number(played.get("last")),
                   console=CONSOLES[console].name)


def command(game_id):
    """The command that plays a game. Only files inside the folders you chose can be opened."""
    console, _name, file = files().get(game_id) or (None, None, None)
    if not console:
        raise ValueError("That game's file has gone. Is its drive connected?")
    ready, chosen = players(console), load()[console]["player"]
    if not ready:
        raise ValueError(f"No emulator for {CONSOLES[console].name} is installed yet. See Settings > Emulators.")
    player = chosen if chosen in ready else ready[0]
    start = program(player)
    if start[0] == "flatpak":  # let it read this one folder, just for this game
        start = [*start[:2], f"--filesystem={file.parent}:ro", *start[2:]]
    words = {"{file}": str(file), "{core}": core(console)}
    return start + [words.get(option, option) for option in EMULATORS[player].options]


# ---------------------------------------------------------------- The guide
def system_folder():
    """Where RetroArch looks for each console's own files."""
    flatpak = HOME / ".var/app/org.libretro.RetroArch/config/retroarch/system"
    return flatpak if flatpak.parent.is_dir() else HOME / ".config/retroarch/system"


def guide(console, folder="", count=0):
    """How to set up one console, step by step. "done" is only ticked when Ember can check it."""
    about, ready = CONSOLES[console], players(console)
    player = ready[0] if ready else _easiest(console)
    emulator, here = EMULATORS[player], bool(program(player))
    steps = [{"title": f"Get {emulator.name}", "done": here, "button": "" if here or emulator.home else f"Get {emulator.name}", "link": f"get:{player}",
              "text": f"{emulator.name} is installed." if here else
              f"It isn't in your app store, and there are lots of fakes with viruses in them. The real one is only on GitHub, at {emulator.home}. "
              f"Get the Linux AppImage, put it in your Applications folder, then right-click it, choose Properties and turn on “Is executable”." if emulator.home else
              f"It's a free program that plays {about.name} games. The button opens it in your app store. Press Install there, then come back."}]
    if player == "retroarch":
        part = bool(core(console))
        steps.append({"title": f"Add the {about.name} part", "done": part, "button": "" if part or not here else "Open RetroArch", "link": "open:retroarch",
                      "text": "RetroArch is ready for this console." if part else
                      f"RetroArch needs one small download for each console. Open Online Updater, then Core Downloader, then choose “{about.part}”."})
    if about.bios:
        place = "Put it in RetroArch's system folder." if player == "retroarch" else f"{emulator.name} asks for it the first time you open it."
        steps.append({"title": "Add the console's start-up file (BIOS)", "done": False,
                      "text": f"Copy it from your own {about.name}: {about.bios}. {place}",
                      "button": "Open that folder" if player == "retroarch" and here else "", "link": "system"})
    else:
        steps.append({"title": "Check for extra files", "done": not about.note, "text": about.note or "This console doesn't need any.", "button": "", "link": ""})
    kinds = [f".{kind}" for kind in about.files.split()]
    steps.append({"title": "Choose your games folder", "done": count > 0, "button": "Change folder" if folder else "Choose the folder", "link": "folder",
                  "text": f"{count} game{'s' * (count != 1)} found in {folder}" if count else
                  (f"No games found in {folder}. " if folder else "") + f"The files should end in {', '.join(kinds[:-1])}{' or ' * (len(kinds) > 1)}{kinds[-1]}."})
    steps.append({"title": "Check your controller", "done": False, "button": f"Open {emulator.name}" if here else "", "link": f"open:{player}",
                  "text": f"Open {emulator.name} once and look at the controller part of its settings. You only do this once."})
    steps.append({"title": "Play", "done": False, "button": "Show my games" if count else "", "link": "library",
                  "text": f"Your games {'are' if count else 'will be'} in the Library, under Emulators. Press Play like any other game."})
    return steps


def _easiest(console):
    """The emulator to suggest. App stores don't have DuckStation."""
    return next(player for player in CONSOLES[console].players if player != "duckstation")


# ---------------------------------------------------------------- What the screens use
class Emulators(QObject):
    changed = Signal()

    def __init__(self, ember, jobs):
        super().__init__(ember)
        self._ember, self._jobs, self._list = ember, jobs, []
        self.installed = []  # for the buttons that open each emulator

    @Slot()
    def refresh(self):
        def job():
            counts = {}
            for console, _name, _file in files().values():
                counts[console] = counts.get(console, 0) + 1
            rows = []
            installed = [(emulator.name, f"open:{name}") for name, emulator in EMULATORS.items() if program(name)]
            for name, saved in load().items():
                ready, console = players(name), CONSOLES[name]
                best = _easiest(name)
                rows.append({
                    "id": name, "name": console.name, "folder": saved["folder"], "count": counts.get(name, 0),
                    "player": saved["player"] if saved["player"] in ready else (ready or [""])[0],
                    "players": [{"name": EMULATORS[player].name, "path": player} for player in ready],
                    "get": best, "getName": EMULATORS[best].name, "inStore": not EMULATORS[best].home,
                    "needsCore": best == "retroarch" and not ready and bool(program("retroarch")),
                })
            return sorted(rows, key=lambda row: row["name"]), installed

        def done(result, _error):
            self._list, self.installed = result or ([], [])
            self.changed.emit()

        self._jobs.run(job, done)

    def _save(self, choices):
        storage.write_json(FOLDERS, choices)
        self.refresh()
        self._ember.scan()

    @Slot(str, "QUrl")
    def choose(self, console, url):
        """Use a folder for one console."""
        folder = url.toLocalFile()
        if Path(folder) in (Path("/"), HOME):
            self._ember.message.emit("That's too much to look through. Choose the folder with just these games in it.")
        elif console in CONSOLES and Path(folder).is_dir():
            self._save(load() | {console: {"folder": folder, "player": load().get(console, {}).get("player", "")}})

    @Slot("QUrl")
    def chooseAll(self, url):
        """Look for folders named after consoles inside one big folder."""
        folder = Path(url.toLocalFile())
        inside = {re.sub(r"[\W_]", "", path.name.lower()): str(path) for path in folder.iterdir() if path.is_dir()}
        found = {name: {"folder": next(inside[word] for word in console.folders.split() if word in inside), "player": ""}
                 for name, console in CONSOLES.items() if set(console.folders.split()) & set(inside)}
        if found:
            self._save(found | load())
        self._ember.message.emit(f"Found folders for {', '.join(CONSOLES[name].name for name in found)}" if found else
                                 "No console folders in there. Names like snes, ps2 or gamecube are recognised.")

    @Slot(str, str)
    def usePlayer(self, console, player):
        choices = load()
        if console in choices and player in CONSOLES[console].players:
            choices[console]["player"] = player
            self._save(choices)

    @Slot(str)
    def remove(self, console):
        """Take a console out of Ember. Its files stay exactly where they are."""
        self._save({name: saved for name, saved in load().items() if name != console})

    @Slot(str, result="QVariantList")
    def guide(self, console):
        row = next((row for row in self._list if row["id"] == console), {"folder": "", "count": 0})
        return guide(console, row["folder"], row["count"]) if console in CONSOLES else []

    @Slot()
    def openSystemFolder(self):
        folder = system_folder()
        if folder.is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))
        else:
            self._ember.message.emit("Open RetroArch once first, so it can make that folder.")

    consoles = Property("QVariantList", lambda self: self._list, notify=changed)
    known = Property("QVariantList", lambda self: [
        {"name": console.name, "path": name} for name, console in CONSOLES.items()], constant=True)
