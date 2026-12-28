"""Saves Ember's own settings to one file, and puts them back.

API keys and store sign-ins are never included, so the file is safe to keep anywhere.
"""

import os
import re
import time
import zipfile
from pathlib import Path

from ember import art, emulators, storage
from ember.tools import Trouble

FILES = {file.name: file for file in (
    storage.SETTINGS, storage.HISTORY, storage.COLLECTIONS, storage.WINDOWS_GAMES, storage.STEAM_LIBRARY,
    storage.EXTRAS, storage.DAYS, emulators.FOLDERS)}
FOLDERS = {"played": storage.PLAYED, "art": storage.ART / "custom"}
ENTRY = re.compile(r"(played)/([\w.-]+\.json)|(art)/([\w.-]+)/(cover|hero|wide)", re.ASCII)
LIMIT = 500 * 1024 * 1024


def _target(name):
    """Where a file from a backup belongs, or None for anything unexpected."""
    if name in FILES:
        return FILES[name]
    if ".." in name or not ENTRY.fullmatch(name):
        return None
    first, _, rest = name.partition("/")
    return FOLDERS[first] / rest


COPIES = storage.DATA / "copies"  # Ember's own weekly copies


def weekly():
    """Keep a copy from each of the last three weeks, without the pictures, in case something goes wrong."""
    made = sorted(COPIES.glob("Ember settings *.zip"), key=lambda file: file.stat().st_mtime)
    if storage.SETTINGS.is_file() and (not made or time.time() - made[-1].stat().st_mtime > 7 * 86400):
        COPIES.mkdir(parents=True, exist_ok=True, mode=0o700)
        save(COPIES, pictures=False)
        for old in made[:-2]:
            old.unlink()


def save(folder, pictures=True):
    """Write everything to a new file in a folder. Returns the file."""
    path = Path(folder) / f"Ember settings {time.strftime('%Y-%m-%d %H.%M')}.zip"
    # Private from the first moment, and never written through a link to somewhere else.
    file = os.fdopen(os.open(path, os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600), "w+b")
    with file, zipfile.ZipFile(file, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, file in FILES.items():
            if file.is_file():
                archive.write(file, name)
        for name, start in FOLDERS.items():
            for file in sorted(start.rglob("*")) if pictures or name != "art" else ():
                if file.is_file() and _target(inside := f"{name}/{file.relative_to(start)}"):
                    archive.write(file, inside)
    return path


def restore(path):
    """Put a backup back. Everything is checked first, so a bad file changes nothing."""
    try:
        with zipfile.ZipFile(path) as archive:
            entries = [(entry, _target(entry.filename)) for entry in archive.infolist()]
            if (not any(target == storage.SETTINGS for _, target in entries)
                    or sum(entry.file_size for entry, _ in entries) > LIMIT):
                raise Trouble("That isn't an Ember settings backup")
            contents = [(target, archive.read(entry)) for entry, target in entries if target]
    except (OSError, zipfile.BadZipFile) as error:
        raise Trouble("That file couldn't be read as an Ember backup") from error
    for target, data in contents:
        if target.suffix != ".json":
            art.check(data)
    save(storage.DATA)  # so this can be undone too
    for target, data in contents:
        storage.write_bytes(target, data)
