"""Save backups, made by Ludusavi. It knows where thousands of games keep their saves.

Ember keeps the last five copies of each game's saves, and makes a fresh copy before
putting an old one back, so a restore can always be undone.
"""

import json
import re
import shutil
import subprocess
from pathlib import Path

from ember import proton, storage, tools
from ember.sources import HEROIC, HOME, LUTRIS_DATABASES, STEAM
from ember.tools import Trouble

SETTINGS = storage.DATA / "ludusavi"
KEEP = 5
LUTRIS = [*(file.parent for file in LUTRIS_DATABASES), HOME / ".config/lutris",
          HOME / ".var/app/net.lutris.Lutris/config/lutris"]
BACKUP_ID = re.compile(r"(\.|backup-[\w-]{1,40}(\.zip)?)", re.ASCII)


def default_folder():
    return HOME / "Games/Ember Backups"


def _write_settings(folder):
    """Tell Ludusavi where your launchers are. JSON is also valid YAML, which it expects."""
    ours = proton.load().values()
    roots = [(STEAM.resolve(), "steam"), *((root, "heroic") for root in HEROIC),
             *((path, "lutris") for path in LUTRIS if (path / "games").is_dir()),
             *((Path(record["folder"]), "otherWine") for record in ours),
             *((path, "other") for path in {Path(record["path"]).parent for record in ours if record["path"]})]
    place = str(folder)
    storage.write_json(SETTINGS / "config.yaml", {
        "roots": [{"path": str(path), "store": store} for path, store in roots if path.is_dir()],
        "backup": {"path": place, "format": {"chosen": "zip"}, "retention": {"full": KEEP, "differential": 0}},
        "restore": {"path": place},
    })


def _ask(folder, *words, names=(), timeout=900):
    program = tools.need("ludusavi")
    _write_settings(folder)
    try:
        reply = subprocess.run([program, "--config", str(SETTINGS), "--try-manifest-update", *words, "--api",
                                *(["--", *names] if names else [])],
                               env=tools.clean_environment(), stdin=subprocess.DEVNULL, capture_output=True,
                               text=True, errors="replace", timeout=timeout)
        return json.loads(reply.stdout)
    except subprocess.TimeoutExpired as error:
        raise Trouble("The backup took too long, so Ember stopped it") from error
    except ValueError as error:
        if "libgtk" in reply.stderr:
            raise Trouble("The backup tool needs one more part. In a terminal:  sudo apt install libgtk-3-0t64") from error
        raise Trouble("The backup tool couldn't finish. Is there room on the drive?") from error


def title(folder, name, steam_id=""):
    """What Ludusavi calls a game, or "" if it doesn't know it."""
    found = _ask(folder, "find", "--steam-id", steam_id)["games"] if steam_id.isdigit() else {}
    found = found or _ask(folder, "find", "--normalized", names=[name])["games"]
    return max(found, key=lambda known: found[known].get("score") or 0, default="")


def back_up(folder, names=()):
    """Back up some games, or everything that has saves. Returns (games saved, games changed)."""
    Path(folder).mkdir(parents=True, exist_ok=True, mode=0o700)
    reply = _ask(folder, "backup", "--force", names=names)
    overall = reply["overall"]
    changed = overall.get("changedGames") or {}
    return overall["processedGames"], changed.get("new", 0) + changed.get("different", 0)


def backups(folder, known):
    """The copies Ember has of one game's saves, newest first: [{"id", "when"}]."""
    if not Path(folder).is_dir():
        return []
    found = _ask(folder, "backups", names=[known])["games"].get(known) or {}
    copies = [{"id": copy["name"], "when": copy["when"]} for copy in found.get("backups") or []]
    return sorted(copies, key=lambda copy: copy["when"], reverse=True)


def restore(folder, known, backup_id):
    """Put an old copy back, after making a copy of what's there now."""
    if not BACKUP_ID.fullmatch(backup_id):
        raise Trouble("That isn't one of Ember's backups")
    back_up(folder, [known])
    if backup_id not in {copy["id"] for copy in backups(folder, known)}:
        raise Trouble("That copy has just been replaced by a newer one. Choose another.")
    reply = _ask(folder, "restore", "--force", "--backup", backup_id, names=[known])
    if not reply["overall"]["processedGames"]:
        raise Trouble("Nothing was restored")


def used(folder):
    """How much room the backups take."""
    return sum(file.stat().st_size for file in Path(folder).rglob("*") if file.is_file()) if Path(folder).is_dir() else 0


def room(folder):
    """Free and total space where a folder is, or will be: (free, total)."""
    folder = Path(folder)
    while not folder.is_dir() and folder != folder.parent:
        folder = folder.parent
    space = shutil.disk_usage(folder)
    return space.free, space.total
