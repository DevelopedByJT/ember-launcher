"""Which Nexus you have, and whether there's a newer one (see updates.py)."""

import re

from ember import launch
from ember.sources import NEXUS, OLD_NEXUS
from ember.updates import Updates, parts

RECEIPTS = [folder / ".installer-receipt-v1" for folder in launch.NEXUS_INSTALLS]


class Nexus(Updates):
    name, project, tag, place = "Nexus", "domsvoboda/nexus-launcher", "native-v", "Settings > Stores"

    def yours(self):
        """A version number, or "" if there's no Nexus or Ember can't tell. Before 0.6 is the older kind."""
        if any(root.is_dir() for root in NEXUS if root != OLD_NEXUS):
            notes = "".join(file.read_text(encoding="utf-8", errors="replace")[:2048] for file in RECEIPTS if file.is_file())
            return max(re.findall(r"native-v(\d{1,3}\.\d{1,3}\.\d{1,3})", notes, re.ASCII), key=parts, default="")
        if not OLD_NEXUS.is_dir():
            return ""
        named = re.search(r"\d{1,3}\.\d{1,3}\.\d{1,3}", " ".join(launch.nexus_app() or ()), re.ASCII)  # it's in the file's name
        return named[0] if named else "0.5"

    def how(self, version):
        if parts(self._yours) < (0, 6):
            return f"You have {self._yours}. The new {version} is a separate download."
        return f"You have {self._yours}, and {version} is out. Update it in Nexus' own settings."

    def pages(self):
        """A button for the Nexus section on Home, if there's something new."""
        return [(f"Nexus {self._saved['version']} is out", self.link)] if self.link else []
