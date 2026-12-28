"""How long games take to finish, from howlongtobeat.com.

The site has no official way in, so this uses a well-kept community library that
follows its changes. The library's own internet access is swapped for Ember's, so
it can only ever reach sites on Ember's list (see net.py).
"""

import json
import re
from urllib.error import HTTPError

from howlongtobeatpy import HowLongToBeat
from howlongtobeatpy.HTMLRequests import HTMLRequests

from ember import net


class _Reply:
    def __init__(self, status, data=b""):
        self.status_code, self.text = status, data.decode("utf-8", "replace")

    def json(self):
        return json.loads(self.text)


class _GuardedSession:
    """Stands in for the library's internet connection."""

    @staticmethod
    def get(url, params=None, headers=None, timeout=15, data=None):
        try:
            body = data.encode() if data else None
            return _Reply(200, net.fetch(url, params, body, headers, 8 * net.MB, min(timeout, 20)))
        except HTTPError as error:
            return _Reply(error.code)

    post = get


HTMLRequests.CACHED_REQUEST_SESSION = _GuardedSession


def times(titles, pick):
    """Seconds for [main story, main and extras, everything], or an empty list."""
    for title in titles:
        words = re.sub(r"[^\w\s'.&-]", " ", title)
        results = HowLongToBeat(0.0).search(words, similarity_case_sensitive=False)
        if results is None:
            raise OSError("howlongtobeat.com didn't answer")
        match = pick(title, [{"name": name, "entry": entry} for entry in results
                             for name in (entry.game_name, entry.game_alias) if name])
        if match:
            entry = match["entry"]
            hours = (entry.main_story, entry.main_extra, entry.completionist)
            return [round(value * 3600) if value and value > 0 else None for value in hours]
    return []
