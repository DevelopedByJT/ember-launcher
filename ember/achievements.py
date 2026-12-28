"""Your real achievements from Steam, Nexus, Epic and GOG, shown inside Ember.

Steam is asked with your own key. Epic and GOG are asked through the store sign-in you've
already set up in Ember. For Nexus, Ember runs Nexus' own helper, so your Microsoft
sign-in never leaves Nexus. Nothing here can unlock or change an achievement.
"""

import json
import re
import subprocess
import time
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

from ember import art, net, report, storage, stores, tools
from ember.library import GameModel
from ember.sources import HEROIC, ID_RULES, OLD_NEXUS, STORES, nexus_games

SAVED = storage.CACHE / "achievements.json"
STEAM = "https://api.steampowered.com/ISteamUserStats"
STEAM_PICTURES = "https://cdn.cloudflare.steamstatic.com/steamcommunity/public/images/apps"
FRESH = 3600
MOST = 80  # games checked by themselves when you open the page. Any other is checked when you choose it


# The ways to sort one game's achievements, and the list of games. Anything unknown goes last.
ORDERS = {
    "new": lambda entry: (not entry["done"], -entry["when"], -entry["progress"]),
    "old": lambda entry: (not entry["done"], entry["when"] or float("inf"), -entry["progress"]),
    "rare": lambda entry: 101 if entry["percent"] is None else entry["percent"],
    "common": lambda entry: 1 if entry["percent"] is None else -entry["percent"],
    "score": lambda entry: -int((re.match(r"\d{1,6}", entry["score"]) or [0])[0]),
}
GAME_ORDERS = {
    "recent": lambda game: -game["last"],
    "most": lambda game: -game["share"],
    "least": lambda game: game["share"] if game["total"] else 2,
    "name": lambda game: 0,
}


class NotReady(ValueError):
    """Something has to be set up first. The words say what."""


def _entry(name, text="", done=False, when=0, picture="", percent=None, score="", progress=0.0):
    picture = picture if isinstance(picture, str) else ""
    return {"name": str(name)[:160], "text": str(text or "")[:500], "done": bool(done), "when": int(when or 0),
            "picture": picture, "percent": percent, "score": score, "progress": min(1.0, max(0.0, progress))}


def _percent(value):
    try:
        return round(float(value), 1)
    except (TypeError, ValueError):
        return None


def _date(text):
    try:
        return int(datetime.fromisoformat(str(text)).timestamp())
    except ValueError:
        return 0


# ---------------------------------------------------------------- Steam
def _steam_picture(app_id, address):
    """Steam gives several addresses for the same picture. Ember always uses one known server."""
    found = re.search(r"/([0-9a-f]{40})\.jpg$", str(address))
    return f"{STEAM_PICTURES}/{app_id}/{found[1]}.jpg" if found else ""


def steam(game, ember):
    account, key = ember["steam_id"], ember["steam_api_key"]
    if not account or not key:
        raise NotReady("Sign in to Steam in Settings > Stores to see these")
    secret = {"headers": {"x-webapi-key": key}}  # a header, so the key never appears in an address
    try:
        reply = net.fetch_json(f"{STEAM}/GetPlayerAchievements/v1/", params={
            "steamid": account, "appid": game.id, "l": "english"}, **secret)
        mine = (reply.get("playerstats") or {}).get("achievements") or []
    except HTTPError as error:
        if error.code == 400:
            return []  # this game has none
        if error.code == 403:
            raise NotReady("Steam says these are private. In Steam's privacy settings, set Game details to Public") from error
        raise
    if not mine:
        return []
    reply = net.fetch_json(f"{STEAM}/GetSchemaForGame/v2/", params={"appid": game.id, "l": "english"}, **secret)
    about = {entry.get("name"): entry for entry in
             ((reply.get("game") or {}).get("availableGameStats") or {}).get("achievements") or []}
    try:
        reply = net.fetch_json(f"{STEAM}/GetGlobalAchievementPercentagesForApp/v2/", params={"gameid": game.id})
        rare = {entry.get("name"): entry.get("percent") for entry in reply["achievementpercentages"]["achievements"]}
    except (OSError, ValueError, KeyError, TypeError):
        rare = {}  # nice to have, but not worth losing the list over
    found = []
    for entry in mine:
        code = entry.get("apiname")
        more, done = about.get(code) or {}, entry.get("achieved") == 1
        found.append(_entry(more.get("displayName") or entry.get("name") or code, more.get("description") or entry.get("description"),
                            done, entry.get("unlocktime"), _steam_picture(game.id, more.get("icon" if done else "icongray")),
                            _percent(rare.get(code))))
    return found


# ---------------------------------------------------------------- Epic
def epic(game, _ember):
    if "epic" not in stores.accounts():
        raise NotReady("Sign in to Epic in Settings > Stores to see these")
    reply = stores.ask("epic", "achievements", stores.valid("epic", game.id), "--json", timeout=60) or {}
    return [_entry(entry.get("display_name"), entry.get("description"), entry.get("unlocked"), _date(entry.get("unlock_date")),
                   entry.get("icon_link"), _percent((entry.get("rarity") or {}).get("percent")),
                   f"{entry['xp']} XP" if entry.get("xp") else "", float(entry.get("progress") or 0))
            for group in ("completed", "in_progress", "uninitiated", "hidden") for entry in reply.get(group) or []]


# ---------------------------------------------------------------- GOG
def gog(game, _ember):
    if "gog" not in stores.accounts():
        raise NotReady("Sign in to GOG in Settings > Stores to see these")
    app = stores.valid("gog", game.id)
    # Each GOG game signs in under its own number, which comes with the installed game.
    manifests = [stores.FOLDER / "gog/heroic_gogdl/manifests" / app,
                 *(root / "gogdlConfig/heroic_gogdl/manifests" / app for root in HEROIC)]
    client = next(filter(None, map(storage.read_json, manifests)), {})
    number, secret = str(client.get("clientId") or ""), str(client.get("clientSecret") or "")
    if not re.fullmatch(r"\d{5,30}", number) or not re.fullmatch(r"[0-9a-f]{32,128}", secret):
        raise NotReady("GOG only shares these once the game is installed")
    login = stores.ask("gog", "auth", "--client-id", number, "--client-secret", secret) or {}
    if not re.fullmatch(r"\d{5,30}", str(login.get("user_id"))):
        raise NotReady("GOG didn't share this game's achievements")
    reply = net.fetch_json(f"https://gameplay.gog.com/clients/{number}/users/{login['user_id']}/achievements",
                           headers={"Authorization": f"Bearer {login['access_token']}", "X-Gog-Lc": "en-US"})
    return [_entry(entry.get("name"), entry.get("description"), entry.get("date_unlocked"), _date(entry.get("date_unlocked")),
                   entry.get("image_url_unlocked" if entry.get("date_unlocked") else "image_url_locked"),
                   _percent(entry.get("rarity"))) for entry in reply.get("items") or []]


# ---------------------------------------------------------------- Nexus (Xbox)
NEXUS_LABEL = "native-test-profile"  # what the newer Nexus calls its own sign-in


def _nexus_helper(root):
    """How to ask Nexus' own helper program, only if it's inside Nexus' own folder: (command, extra settings)."""
    old = root == OLD_NEXUS
    backends = root / ("xodus-backends" if old else "nexus-backends")
    current = storage.read_json(backends / "current.json")
    file = Path(str(current.get("binaryPath") or "/")) if old else backends / str(current.get("active") or "-") / "xodus-cli"
    file = file.resolve()
    if file.name != "xodus-cli" or not file.is_relative_to(backends.resolve()) or not file.is_file():
        raise NotReady("Open Nexus once and sign in, then try again")
    if old:
        return [str(file)], {}
    # The newer Nexus keeps its sign-in in its own encrypted folder, so its helper has to be shown where.
    sdk = root / "portable-sdk/sdk"
    places = {"HOME": "home", "XDG_STATE_HOME": "state", "XDG_DATA_HOME": "data", "XDG_CONFIG_HOME": "config", "XDG_CACHE_HOME": "cache", "TMPDIR": "tmp"}
    return [str(file), "--credential-store", "portable", "--profile", NEXUS_LABEL], {
        "NEXUS_CREDENTIAL_STORE": "portable", "NEXUS_CREDENTIAL_PROFILE": NEXUS_LABEL, **{name: str(sdk / place) for name, place in places.items()}}


def _xbox_number(root, game_id):
    """Xbox's number for an installed game, from the game's own label."""
    games = storage.read_json(root / "launcher-state.json").get("games") or []
    folder = next((str(game.get("path") or "") for game in games if isinstance(game, dict) and game.get("id") == game_id), "")
    try:
        label = (Path(folder) / "MicrosoftGame.config").read_bytes()[:1_000_000].decode("utf-8", "replace")
    except OSError:
        label = ""
    found = re.search(r"<TitleId>\s*(?:0x)?([0-9a-fA-F]{1,8})\s*</TitleId>", label)
    if not found or not int(found[1], 16):
        raise NotReady("Nexus doesn't have Xbox achievements for this game")
    return str(int(found[1], 16))


def nexus(game, _ember):
    root = nexus_games().get(game.id, (OLD_NEXUS,))[0]
    helper, settings = _nexus_helper(root)
    command = [*helper, "achievements", _xbox_number(root, game.id), "--json"]
    try:
        result = subprocess.run(command, env=tools.clean_environment() | settings, cwd="/", stdin=subprocess.DEVNULL,
                                capture_output=True, text=True, errors="replace", timeout=40)
        reply = json.loads(result.stdout) if result.returncode == 0 else {}
    except (subprocess.TimeoutExpired, ValueError):
        reply = {}
    if reply.get("schema") != 1:
        raise NotReady("Nexus couldn't get these. Open Nexus, check you're signed in, then try again")
    found = []
    for entry in (reply.get("items") or [])[:500]:
        done = entry.get("state") == "unlocked" and not entry.get("revoked")
        found.append(_entry(entry.get("name"), entry.get("description"), done, _date(entry.get("unlockedAt")) if done else 0,
                            entry.get("iconUrl"), None, f"{entry['gamerscore']} G" if entry.get("gamerscore") else "",
                            float(entry.get("progress") or 0) / 100))
    return found


SOURCES = {"steam": steam, "nexus": nexus, "epic": epic, "gog": gog}


def _worth_keeping(key, record):
    store = key.partition("-")[0]
    return (store in SOURCES and ID_RULES[store].fullmatch(key.partition("-")[2]) and isinstance(record, dict)
            and isinstance(record.get("list"), list) and all(isinstance(entry, dict) and "picture" in entry for entry in record["list"]))


# ---------------------------------------------------------------- What the screens use
class Achievements(QObject):
    changed = Signal()
    detailChanged = Signal()
    picturesChanged = Signal()

    def __init__(self, ember, jobs, pictures):
        super().__init__(ember)
        self._ember, self.jobs, self._loader = ember, jobs, pictures
        self._saved = {key: record for key, record in storage.read_json(SAVED).items() if _worth_keeping(key, record)}
        self._problems, self._waiting = {}, set()
        self._chosen, self._pictures, self._asked = "", {}, set()
        self._list = GameModel(self)
        self._share = QTimer(self, singleShot=True, interval=100)  # tell the screen in batches
        self._share.timeout.connect(self.picturesChanged)

    def count(self, key):
        record = self._saved.get(key) or {}
        return f"{record['done']} of {record['total']}" if record.get("total") else ""

    # ------------------------------------------------------------ Getting them
    def look_up(self, game, urgent=False):
        """Fetch one game's achievements, at most once an hour."""
        record = self._saved.get(game.key) or {}
        changed = game.last_played > record.get("at", 0)  # played since the last look
        if (game.store not in SOURCES or game.key in self._waiting
                or (time.time() - record.get("at", 0) < (FRESH if urgent or changed else 24 * FRESH))):
            return
        self._waiting.add(game.key)
        about_me = {"steam_id": self._ember.setting("steam_id"), "steam_api_key": self._ember.api_key("steam_api_key")}

        def job():
            found = SOURCES[game.store](game, about_me)
            time.sleep(0.4)  # be polite when checking many games
            return found

        def done(found, error):
            self._waiting.discard(game.key)
            self._problems.pop(game.key, None)
            if error:
                known = isinstance(error, (NotReady, stores.Trouble))
                self._problems[game.key] = str(error) if known else "Couldn't get these. Check your connection and try again"
                if not known and not isinstance(error, (OSError, ValueError)):
                    report.error(error, "Achievements")
            else:
                self._saved[game.key] = {"at": int(time.time()), "done": sum(entry["done"] for entry in found),
                                         "total": len(found), "list": found}
                storage.write_json(SAVED, self._saved)
                self._ember.refresh(game.key)
            self._show(game.key == self._chosen)

        self.jobs.run(job, done, urgent)

    @Slot()
    def open(self):
        """The page is showing: check the games you've played, most recent first."""
        games = [game for game in self._ember.games() if game.store in SOURCES and (game.last_played or game.store == "nexus")]
        for game in sorted(games, key=lambda game: -game.last_played)[:MOST]:
            self.look_up(game)
        self._show()

    @Slot(str)
    def choose(self, key):
        game = self._ember.game_by_key(key)
        self._chosen = key if game else ""
        if game:
            self.look_up(game, urgent=True)
        self._show(True)

    @Slot()
    def tryAgain(self):
        self._saved.get(self._chosen, {})["at"] = 0
        self.choose(self._chosen)

    @Slot(str)
    def picture(self, address):
        """Fetch one picture, when its achievement comes into view."""
        if not address or address in self._asked:
            return
        self._asked.add(address)

        def done(code, _error):
            if code:
                self._pictures[address] = code
                self._share.isActive() or self._share.start()

        self._loader.run(lambda: art.remember(address), done)

    # ------------------------------------------------------------ What to show
    def _show(self, chosen_too=False):
        """Only the parts that changed are redrawn, so your place is kept while games are being checked."""
        self._list.show(self._games())
        self.changed.emit()
        if chosen_too:
            self.detailChanged.emit()

    def sort(self):
        """You chose a different order in the drop-down lists."""
        self._show(True)

    def _games(self):
        rows = []
        for row in self._ember.model.rows:
            record = self._saved.get(row["key"]) or {}
            if row["store"] not in SOURCES or row["hidden"] or not (
                    record.get("total") or row["key"] == self._chosen or (row["store"] == "nexus" and not record)):
                continue
            total = record.get("total", 0)
            rows.append({"key": row["key"], "name": row["name"], "cover": row["cover"], "store": row["store"],
                         "storeName": STORES[row["store"]], "done": record.get("done", 0), "total": total, "last": row["last"],
                         "share": record["done"] / total if total else 0})
        first = GAME_ORDERS[self._ember.setting("achievement_games")]
        return sorted(rows, key=lambda row: (first(row), row["name"].casefold()))

    def _detail(self):
        game = self._ember.details(self._chosen)
        record = self._saved.get(self._chosen) or {}
        found = sorted(record.get("list") or [], key=ORDERS[self._ember.setting("achievement_order")])
        return {"game": game, "list": found, "done": record.get("done", 0), "total": record.get("total", 0),
                "checked": bool(record), "waiting": self._chosen in self._waiting, "problem": self._problems.get(self._chosen, ""), "scored": any(entry["score"] for entry in found)}

    games = Property(QObject, lambda self: self._list, constant=True)
    first = Property(str, lambda self: self._list.rows[0]["key"] if self._list.rows else "", notify=changed)
    stores = Property("QVariantList", lambda self: [
        {"id": store, "name": STORES[store]} for store in SOURCES if any(row["store"] == store for row in self._list.rows)], notify=changed)
    detail = Property("QVariantMap", _detail, notify=detailChanged)
    checking = Property(int, lambda self: len(self._waiting), notify=changed)
    pictures = Property("QVariantMap", lambda self: self._pictures, notify=picturesChanged)
