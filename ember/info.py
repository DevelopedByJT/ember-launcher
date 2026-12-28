"""Looks up descriptions, times to beat, and how well a game runs on Linux.

Steam's public store page is asked first and needs no key. IGDB fills the gaps
if you've added its keys. Times to beat come from HowLongToBeat, or IGDB if it
doesn't know the game. Only the game's name or Steam number is sent.
"""

import html
import re
import time

from ember import hltb, net

STEAM_API = "https://store.steampowered.com/api"
STEAM_PICTURES = "https://shared.akamai.steamstatic.com/store_item_assets/steam/apps"
IGDB_PICTURES = "https://images.igdb.com/igdb/image/upload"
IGDB_KEYS = ("igdb_client_id", "igdb_client_secret")
DAY = 86400
VERSION = 3  # raise this when more details are collected, so old records are refreshed
EDITIONS = re.compile(
    r"\b(legacy|definitive|complete|deluxe|ultimate|gold|standard|anniversary|enhanced"
    r"|game of the year|goty|special)\s+edition\b"
)
_token = {"value": "", "until": 0}


def simple(name):
    return re.sub(r"[\W_]", "", re.sub("[™®©]", "", name).lower())


def without_edition(name):
    return EDITIONS.sub("", name.lower()).strip()


def pick(name, results):
    """The result with the same title, or None. A wrong game is worse than no game."""
    for wanted in dict.fromkeys((simple(name), simple(without_edition(name)))):
        for result in results:
            if wanted and simple(result.get("name", "")) == wanted:
                return result
    return None


def is_fresh(record, has_igdb):
    """Trust complete details for 30 days, and look again for missing ones the next day."""
    if record.get("version") != VERSION or (has_igdb and not record.get("igdb")):
        return False
    complete = record.get("summary") and record.get("times")
    return time.time() - record.get("at", 0) < (30 if complete else 1) * DAY


# ---------------------------------------------------------------- Steam store
def _from_steam(name, steam_id):
    language = {"l": "english", "cc": "gb"}
    if not steam_id:
        reply = net.fetch_json(f"{STEAM_API}/storesearch/", params={"term": name, **language})
        match = pick(name, reply.get("items", []))
        if not match:
            return {}
        steam_id = str(int(match["id"]))
    reply = net.fetch_json(f"{STEAM_API}/appdetails", params={"appids": steam_id, **language})
    data = (reply or {}).get(steam_id, {}).get("data") or {}
    year = re.search(r"\b(19|20)\d\d\b", (data.get("release_date") or {}).get("date", ""))
    folder = f"{STEAM_PICTURES}/{steam_id}"
    return {
        "summary": html.unescape(data.get("short_description", "")),
        "genres": [genre["description"] for genre in data.get("genres", [])],
        "year": year[0] if year else "",
        "developer": ", ".join((data.get("developers") or [])[:2]),
        "publisher": ", ".join((data.get("publishers") or [])[:2]),
        "steam_id": steam_id if data else "",
        "linux": bool((data.get("platforms") or {}).get("linux")),
        "links": {
            "cover": [f"{folder}/library_600x900_2x.jpg", f"{folder}/library_600x900.jpg"],
            "hero": [f"{folder}/library_hero.jpg"],
            "wide": [url for url in (data.get("header_image"), f"{folder}/header.jpg") if url],
        },
    }


# ---------------------------------------------------------------- IGDB
def _igdb(endpoint, query, keys):
    if time.time() > _token["until"]:
        reply = net.fetch_json(
            "https://id.twitch.tv/oauth2/token",
            body=net.urlencode({
                "client_id": keys["igdb_client_id"],
                "client_secret": keys["igdb_client_secret"],
                "grant_type": "client_credentials",
            }).encode(),
        )
        _token.update(value=reply["access_token"], until=time.time() + reply["expires_in"] - 120)
    headers = {"Client-ID": keys["igdb_client_id"], "Authorization": f"Bearer {_token['value']}"}
    return net.fetch_json(f"https://api.igdb.com/v4/{endpoint}", body=query.encode(), headers=headers)


def forget_igdb_login():
    _token.update(value="", until=0)


def _from_igdb(name, keys):
    clean = re.sub(r'["\\;]', " ", without_edition(name))
    fields = ("name,summary,genres.name,first_release_date,"
              "cover.image_id,artworks.image_id,screenshots.image_id")
    game = pick(name, _igdb("games", f'search "{clean}"; fields {fields}; limit 20;', keys))
    if not game:
        return {}
    times = _igdb("game_time_to_beats",
                  f"fields hastily,normally,completely; where game_id = {int(game['id'])};", keys)
    times = times[0] if times else {}

    def pictures(size, *groups):
        ids = [picture.get("image_id", "") for group in groups for picture in group or []]
        return [f"{IGDB_PICTURES}/{size}/{i}.jpg" for i in ids[:2] if re.fullmatch(r"\w+", i)]

    released = game.get("first_release_date")
    return {
        "summary": game.get("summary", ""),
        "genres": [genre["name"] for genre in game.get("genres", [])],
        "year": time.strftime("%Y", time.gmtime(released)) if released else "",
        "igdb_times": [times.get(pace) for pace in ("hastily", "normally", "completely")],
        "links": {
            "cover": pictures("t_cover_big_2x", [game.get("cover") or {}]),
            "hero": pictures("t_1080p", game.get("artworks"), game.get("screenshots")),
        },
    }


# ---------------------------------------------------------------- ProtonDB
def _rating(record):
    """What other Linux players say about running this game, from protondb.com."""
    if record.get("linux"):
        return {"rating": "native"}
    if not record.get("steam_id"):
        return {}
    try:
        reply = net.fetch_json(f"https://www.protondb.com/api/v1/reports/summaries/{record['steam_id']}.json")
        return {"rating": str(reply["tier"]), "reports": int(reply["total"])}
    except (OSError, ValueError, KeyError, TypeError):
        return {}  # nobody has reported on it yet


# ---------------------------------------------------------------- All together
def lookup(game, keys):
    """Everything we can find about a game. Raises if there's no connection."""
    use_igdb = all(keys.get(name) for name in IGDB_KEYS)
    found = [_from_steam(game.name, game.id if game.store == "steam" else "")]
    if use_igdb:
        found.append(_from_igdb(game.name, keys))
    if game.store == "emulated":  # the original comes first, and its PC version's Linux rating means nothing
        found.reverse()
        for source in found:
            source.pop("steam_id", None)
            source.pop("linux", None)
    record = {"at": time.time(), "version": VERSION, "igdb": use_igdb, "links": {}}
    for source in found:
        for kind, urls in source.pop("links", {}).items():
            record["links"].setdefault(kind, []).extend(urls)
        for name, value in source.items():
            record[name] = record.get(name) or value
    record |= _rating(record)
    try:
        titles = dict.fromkeys((game.name, without_edition(game.name)))
        record["times"] = hltb.times(titles, pick)
        record["times_from"] = "HowLongToBeat"
    except (OSError, ValueError, KeyError, TypeError, AttributeError, net.Blocked):
        record["times"] = []  # the site is down or has changed: keep everything else
    if not any(record["times"]) and any(record.get("igdb_times") or []):
        record.update(times=record["igdb_times"], times_from="IGDB")
    return record
