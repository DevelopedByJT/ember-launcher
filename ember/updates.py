"""Tells you when there's a newer Ember or Nexus. Ember only looks. It never downloads or changes either one."""

import re
import time

from PySide6.QtCore import Property, QObject, Signal, Slot

from ember import __version__, net, storage


def parts(version):
    return tuple(int(part) for part in version.split("."))


class Updates(QObject):
    """Looks at a GitHub project's list of finished versions, once a day."""

    changed = Signal()
    name, project, tag, place = "Ember", "DevelopedByJT/ember-launcher", "v", "Settings > About"

    def __init__(self, ember, jobs):
        super().__init__(ember)
        self._ember, self._jobs = ember, jobs
        self._file = storage.CACHE / f"{self.name.lower()}-update.json"
        self._saved = storage.read_json(self._file)
        if not self._number(f"{self.tag}{self._saved.get('version')}"):
            self._saved = {}
        self._yours = self.yours()

    def yours(self):
        """The version you have, or "" if Ember can't tell."""
        return __version__

    def how(self, version):
        return f"You have {self._yours}, and {version} is out. It's best to stay up to date, because new versions can fix security problems."

    def _number(self, tag):
        found = re.fullmatch(re.escape(self.tag) + r"(\d{1,3}\.\d{1,3}\.\d{1,3})", str(tag), re.ASCII)
        return found and found[1]

    def newest(self):
        """The newest finished version, such as "0.6.4"."""
        releases = net.fetch_json(f"https://api.github.com/repos/{self.project}/releases", params={"per_page": 30})
        found = [self._number(release.get("tag_name")) for release in releases if not release.get("draft") and not release.get("prerelease")]
        return ".".join(map(str, max(map(parts, filter(None, found)))))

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
                    self._ember.message.emit(f"Couldn't check for a newer {self.name}. Try again later.")
                return
            version, self._yours = result
            told = self._saved.get("told") == version
            self._saved = {"version": version, "at": int(time.time()), "told": version}
            storage.write_json(self._file, self._saved)
            self.changed.emit()
            if self.words and not (quietly and told):
                self._ember.message.emit(f"{self.name} {version} is out, and you have {self._yours}. See {self.place}.")
            elif not quietly:
                self._ember.message.emit(f"{self.name} is up to date" if self._yours else f"The newest {self.name} is {version}")

        self._jobs.run(lambda: (self.newest(), self.yours()), done)

    def _words(self):
        version = self._saved.get("version")
        return self.how(version) if version and self._yours and parts(version) > parts(self._yours) else ""

    def _link(self):
        return f"https://github.com/{self.project}/releases/tag/{self.tag}{self._saved['version']}" if self._words() else ""

    words = Property(str, _words, notify=changed)
    link = Property(str, _link, notify=changed)
