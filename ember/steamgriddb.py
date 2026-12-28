"""Artwork from SteamGridDB, using its official API and your own free key."""

import re
from urllib.error import HTTPError
from urllib.parse import quote

from ember import info, net

SITE = "https://www.steamgriddb.com"
# What each kind of Ember picture is called on the site.
KINDS = {
    "cover": ("grids", {"dimensions": "600x900,660x930,342x482"}),
    "hero": ("heroes", {}),
    "wide": ("grids", {"dimensions": "920x430,460x215"}),
}
# The site's one-click button opens links like sgdb://boop/grid/12345
LINK = re.compile(r"sgdb://boop/(grid|hero)/(\d{1,12})(?:/\w{0,20})?/?")
TEST_LINK = "sgdb://boop/test"


class SiteError(Exception):
    """A problem worth showing to the user, in plain words."""


def _ask(path, key, **params):
    if not key:
        raise SiteError("Add your free SteamGridDB key first.")
    try:
        reply = net.fetch_json(f"{SITE}/api/v2/{path}", params=params,
                               headers={"Authorization": f"Bearer {key}"})
    except HTTPError as error:
        if error.code == 404:
            return []
        if error.code in (401, 403):
            raise SiteError("SteamGridDB didn't accept your key. Check it in Settings.") from error
        raise SiteError(f"SteamGridDB had a problem (error {error.code}). Try again soon.") from error
    return reply.get("data") or []


def search(text, key):
    found = _ask(f"search/autocomplete/{quote(text, safe='')}", key)
    return [{"id": int(game["id"]), "name": game.get("name", "")} for game in found[:8]]


def matches(game, key):
    """Likely games on the site, best first."""
    if game.store == "steam":
        exact = _ask(f"games/steam/{game.id}", key)
        if exact:
            return [{"id": int(exact["id"]), "name": exact.get("name", "")}]
    found = search(game.name, key) or search(info.without_edition(game.name), key)
    best = info.pick(game.name, found)
    return sorted(found, key=lambda option: option is not best)


def pictures(site_game, kind, key, page=0):
    """One page of pictures, most popular first."""
    path, filters = KINDS[kind]
    found = _ask(f"{path}/game/{int(site_game)}", key, types="static", nsfw="false", page=page, **filters)
    return [
        {"key": str(int(item["id"])), "url": item["url"], "thumb": item.get("thumb") or item["url"],
         "author": (item.get("author") or {}).get("name") or ""}
        for item in found if item.get("url")
    ]


def picture_from_link(site_game, link, key):
    """Turn a one-click link into (kind, address). Only looks at the game you're editing."""
    match = LINK.fullmatch(link)
    if not match:
        raise SiteError("Ember can only use covers, backgrounds and wide pictures from the site.")
    path = "grids" if match[1] == "grid" else "heroes"
    for page in range(40):
        found = _ask(f"{path}/game/{int(site_game)}", key, types="static,animated", nsfw="any", humor="any", page=page)
        for item in found:
            if str(item.get("id")) == match[2]:
                tall = item.get("height", 0) > item.get("width", 0)
                return ("hero" if path == "heroes" else "cover" if tall else "wide"), item["url"]
        if not found:
            break
    raise SiteError("That picture belongs to a different game. Open the site from the game you want to change.")
