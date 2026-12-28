"""The only place Ember talks to the internet.

Every request must be HTTPS, to a site on the list below, and within a size limit.
"""

import json
import socket
import urllib.request
from urllib.parse import urlencode, urlsplit

SITES = {
    "store.steampowered.com",
    "api.steampowered.com",
    "steamcommunity.com",
    "id.twitch.tv",
    "api.igdb.com",
    "images.igdb.com",
    "howlongtobeat.com",
    "www.protondb.com",
    # Home's launcher sections: Epic, GOG and Game Pass
    "store-site-backend-static.ak.epicgames.com",
    "cdn1.epicgames.com",
    "cdn2.unrealengine.com",
    "catalog.gog.com",
    "images.gog-statics.com",
    "catalog.gamepass.com",
    "displaycatalog.mp.microsoft.com",
    "store-images.s-microsoft.com",
    "embed.gog.com",
    "gamesdb.gog.com",
    "images.gog.com",
    "m.media-amazon.com",
    # Achievements: GOG's list, and the pictures from Epic and Xbox
    "gameplay.gog.com",
    "shared-static-prod.epicgames.com",
    "images-eds-ssl.xboxlive.com",
    # Helper programs. Their fingerprints are checked too (see tools.py).
    "github.com",
    "api.github.com",  # is there a newer Ember or Nexus?
    "release-assets.githubusercontent.com",
}
SITE_ENDINGS = (".steamstatic.com", ".steamgriddb.com", ".gog-statics.com")  # picture servers
MOVES = {("github.com", "release-assets.githubusercontent.com")}  # where GitHub keeps downloads
MB = 1024 * 1024


class Blocked(Exception):
    pass


def check(url):
    """Return the site name if Ember is allowed to contact it, or raise."""
    parts = urlsplit(url)
    host = parts.hostname or ""
    if parts.scheme != "https" or parts.username or parts.port not in (None, 443):
        raise Blocked("Only plain HTTPS addresses are allowed")
    if host not in SITES and not host.endswith(SITE_ENDINGS):
        raise Blocked(f"{host} is not on Ember's list of allowed sites")
    return host


class _SameSiteRedirects(urllib.request.HTTPRedirectHandler):
    """Refuse redirects to another site, so keys can't be sent elsewhere."""

    def redirect_request(self, request, response, code, message, headers, new_url):
        old, new = check(request.full_url), check(new_url)
        if old != new and (old, new) not in MOVES:
            raise Blocked("Redirect to a different site refused")
        return super().redirect_request(request, response, code, message, headers, new_url)


# Cookies are kept in memory only, and forgotten when Ember closes.
_opener = urllib.request.build_opener(_SameSiteRedirects, urllib.request.HTTPCookieProcessor())


def reachable(site, timeout=3):
    """Whether a site answers at all. Nothing is sent."""
    try:
        with socket.create_connection((site, 443), timeout):
            return True
    except OSError:
        return False


def fetch(url, params=None, body=None, headers=None, limit=4 * MB, timeout=15):
    if params:
        url = f"{url}?{urlencode(params)}"
    check(url)
    request = urllib.request.Request(
        url, data=body, headers={"User-Agent": "Ember-Launcher/1.0", **(headers or {})}
    )
    with _opener.open(request, timeout=timeout) as reply:
        data = reply.read(limit + 1)
    if len(data) > limit:
        raise Blocked("Reply was larger than allowed")
    return data


def fetch_json(url, **options):
    return json.loads(fetch(url, **options))
