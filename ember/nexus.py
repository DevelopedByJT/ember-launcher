"""Tells you when there's a newer Nexus. Ember only looks. It never downloads or changes Nexus."""

import re
import time

from PySide6.QtCore import Property, QObject, Signal, Slot

from ember import launch, net, storage
from ember.sources import NEXUS, OLD_NEXUS

RELEASES = "https://api.github.com/repos/domsvoboda/nexus-launcher/releases"
PAGE = "https://github.com/domsvoboda/nexus-launcher/releases/tag/native-v"
SAVED = storage.CACHE / "nexus-update.json"
TAG = re.compile(r"native-v(\d{1,3})\.(\d{1,3})\.(\d{1,3})", re.ASCII)
RECEIPTS = [folder / ".installer-receipt-v1" for folder in launch.NEXUS_INSTALLS]


def newest():
    """The newest finished version, such as "0.6.4"."""
    found = [TAG.fullmatch(str(release.get("tag_name"))) for release in net.fetch_json(RELEASES, params={"per_page": 30})
             if not release.get("draft") and not release.get("prerelease")]
    return ".".join(map(str, max(tuple(map(int, tag.groups())) for tag in found if tag)))


def yours():
    """What's on this computer: a version number, or "" if there's no Nexus or Ember can't tell. Before 0.6 is the older kind."""
    if any(root.is_dir() for root in NEXUS if root != OLD_NEXUS):
        notes = "".join(file.read_text(encoding="utf-8", errors="replace")[:2048] for file in RECEIPTS if file.is_file())
        return ".".join(map(str, max((tuple(map(int, tag)) for tag in TAG.findall(notes)), default=())))
    if not OLD_NEXUS.is_dir():
        return ""
    named = re.search(r"\d{1,3}\.\d{1,3}\.\d{1,3}", " ".join(launch.nexus_app() or ()), re.ASCII)  # it's in the file's name
    return named[0] if named else "0.5"


def _parts(version):
    return tuple(int(part) for part in version.split("."))


class Nexus(QObject):
    changed = Signal()

    def __init__(self, ember, jobs):
        super().__init__(ember)
        self._ember, self._jobs = ember, jobs
        self._saved = storage.read_json(SAVED)
        if not TAG.fullmatch(f"native-v{self._saved.get('version')}"):
            self._saved = {}
        self._yours = yours()

    def begin(self):
        """Once a day, a little after Ember opens."""
        if self._yours and self._ember.setting("online_info") and time.time() - self._saved.get("at", 0) > 86400:
            self._check(quietly=True)

    @Slot()
    def check(self):
        self._check(quietly=False)

    def _check(self, quietly):
        def done(result, error):
            if error:
                if not quietly:
                    self._ember.message.emit("Couldn't check for a newer Nexus. Try again later.")
                return
            version, self._yours = result
            told = self._saved.get("told") == version
            self._saved = {"version": version, "at": int(time.time()), "told": version}
            storage.write_json(SAVED, self._saved)
            self.changed.emit()
            self._ember.hub.changed.emit()
            if self._words() and not (quietly and told):
                self._ember.message.emit(f"Nexus {version} is out, and you have {self._yours}. See Settings > Stores.")
            elif not quietly:
                self._ember.message.emit("Nexus is up to date" if self._yours else f"The newest Nexus is {version}")

        self._jobs.run(lambda: (newest(), yours()), done)

    def _words(self):
        version = self._saved.get("version")
        if not version or not self._yours or _parts(version) <= _parts(self._yours):
            return ""
        if _parts(self._yours) < (0, 6):
            return f"You have {self._yours}. The new {version} is a separate download."
        return f"You have {self._yours}, and {version} is out. Update it in Nexus' own settings."

    def pages(self):
        """A button for the Nexus section on Home, if there's something new."""
        return [(f"Nexus {self._saved['version']} is out", PAGE + self._saved["version"])] if self._words() else []

    words = Property(str, _words, notify=changed)
    link = Property(str, lambda self: PAGE + self._saved["version"] if self._words() else "", notify=changed)
