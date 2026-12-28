"""The small helper programs Ember downloads once and runs for you.

Each one is fixed to a version Ember was tested with. The download's fingerprint must
match exactly, or it's thrown away, so nobody can swap in a different file.
"""

import hashlib
import io
import os
import shutil
import tarfile
from dataclasses import dataclass

from ember import net, storage

GITHUB = "https://github.com"
PRIVATE = ("LD_LIBRARY_PATH", "LD_PRELOAD", "PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV", "QT_PLUGIN_PATH",
           "QT_QUICK_CONTROLS_STYLE", "PROTON_LOG", "WINEPREFIX", "PROTONPATH", "GAMEID", "STORE", "PROTON_VERB")


class Trouble(ValueError):
    """Something the user can fix, in plain words."""


@dataclass(frozen=True)
class Tool:
    version: str
    url: str
    sha256: str
    inside: str = ""  # the one file to take out of an archive


TOOLS = {
    "umu-run": Tool(  # runs Windows games
        "1.4.4", f"{GITHUB}/Open-Wine-Components/umu-launcher/releases/download/1.4.4/umu-launcher-1.4.4-zipapp.tar",
        "eb590691841f7fad3fc3ad8fd5db4ccb87849fe7948e62b28ece7a4ee48cc851", "umu/umu-run"),
    "legendary": Tool(  # Epic Games
        "0.20.43", f"{GITHUB}/Heroic-Games-Launcher/legendary/releases/download/0.20.43/legendary_linux_x86_64",
        "2b82497051afd95670994146e6038d6e1c98a1c60c21949def668b52aef7d3f7"),
    "gogdl": Tool(  # GOG
        "1.4.1", f"{GITHUB}/Heroic-Games-Launcher/heroic-gogdl/releases/download/v1.4.1/gogdl_linux_x86_64",
        "685d550ee0ccc509e368da375822a44226206ffe39c5ed1bb8967014aab3dd2c"),
    "nile": Tool(  # Amazon Games
        "1.2.0", f"{GITHUB}/imLinguin/nile/releases/download/v1.2.0/nile_linux_x86_64",
        "d73519514df9d52c50c6feec629373cc3a0d9504e087b6c7372a8ca8a95e7bfe"),
    "ludusavi": Tool(  # save backups
        "0.31.0", f"{GITHUB}/mtkennerly/ludusavi/releases/download/v0.31.0/ludusavi-v0.31.0-linux.tar.gz",
        "7322ff45d41eae7ae064a80d8c9ecccc5b8fb6fc090a603a66369cd4b054068d", "ludusavi"),
}


def _file(name):
    return storage.DATA / "tools" / f"{name}-{TOOLS[name].version}"


def path(name):
    """Where a tool is, or None if it hasn't been downloaded. Your system's own umu comes first."""
    file = _file(name)
    return (name == "umu-run" and shutil.which(name)) or (str(file) if file.is_file() else None)


def need(name):
    found = path(name)
    if not found:
        raise Trouble(f"{name} isn't here yet. Try again from Ember, and it will be downloaded.")
    return found


def get(name):
    """Download a tool if it's missing, and check it before keeping it."""
    if path(name):
        return
    tool = TOOLS[name]
    data = net.fetch(tool.url, limit=20 * net.MB, timeout=60)
    if hashlib.sha256(data).hexdigest() != tool.sha256:
        raise Trouble(f"The {name} download didn't match its fingerprint, so Ember threw it away. Try again later.")
    if tool.inside:  # take out one file, and unpack nothing else
        with tarfile.open(fileobj=io.BytesIO(data)) as archive:
            data = archive.extractfile(tool.inside).read()
    storage.write_bytes(_file(name), data)
    _file(name).chmod(0o700)


def clean_environment():
    """Your normal settings, without the ones that belong to Ember itself."""
    return {name: value for name, value in os.environ.items() if name not in PRIVATE}
