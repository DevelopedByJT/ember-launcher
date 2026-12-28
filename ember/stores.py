"""Epic, GOG and Amazon: signing in, listing your games, installing and starting them.

The work is done by legendary, gogdl and nile, the same free tools Heroic uses. Ember
keeps its own sign-in, separate from Heroic's. You always sign in on the store's own
website. Ember only gets a one-time code, never your password.
"""

import csv
import io
import json
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

from ember import net, storage, tools
from ember.sources import ID_RULES, number
from ember.tools import Trouble

FOLDER = storage.DATA / "stores"
ACCOUNTS = FOLDER / "accounts.json"
GOG_LOGIN = FOLDER / "gog/auth.json"
TOOL = {"epic": "legendary", "gog": "gogdl", "amazon": "nile"}
SETTINGS = {  # tells each tool to keep its files with Ember's
    "LEGENDARY_CONFIG_PATH": str(FOLDER / "epic"),
    "GOGDL_CONFIG_PATH": str(FOLDER / "gog"),
    "NILE_CONFIG_PATH": str(FOLDER / "amazon"),
}
LOGIN_PAGES = {
    "epic": "https://www.epicgames.com/id/login?redirectUrl=https%3A%2F%2Fwww.epicgames.com%2Fid%2Fapi%2Fredirect"
            "%3FclientId%3D34a02cf8f4414e29b15921876da36f9a%26responseType%3Dcode",
    "gog": "https://auth.gog.com/auth?client_id=46899977096215655&redirect_uri=https%3A%2F%2Fembed.gog.com"
           "%2Fon_login_success%3Forigin%3Dclient&response_type=code&layout=client2",
}
CODES = {  # where the one-time code is, in whatever was pasted
    "epic": re.compile(r"(?:authorizationCode\W+|^)([0-9a-f]{32})\b", re.ASCII),
    "gog": re.compile(r"(?:[?&]code=|^)([\w-]{40,600})(?=&|$)", re.ASCII),
    "amazon": re.compile(r"(?:openid\.oa2\.authorization_code=|^)([\w-]{12,200})(?=&|$)", re.ASCII),
}
_amazon_login = {}  # nile's half of a sign-in that's in progress


# ---------------------------------------------------------------- Running the tools
def environment():
    return tools.clean_environment() | SETTINGS | {"PYTHONUNBUFFERED": "1"}


def command(store, *words):
    first = [tools.need(TOOL[store])]
    if store == "gog":
        first += ["--auth-config-path", str(GOG_LOGIN)]
    if store == "epic":
        first += ["-y"]  # never stop to ask a question nobody can see
    return first + [str(word) for word in words]


def _run(store, *words, timeout=90):
    for folder in SETTINGS.values():
        Path(folder).mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        return subprocess.run(command(store, *words), env=environment(), cwd=FOLDER, stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired as error:
        raise Trouble("That took too long. Check your internet connection and try again.") from error


def ask(store, *words, timeout=90):
    """Run a tool and read the JSON it answers with. None if it couldn't answer."""
    for line in reversed(_run(store, *words, timeout=timeout).stdout.splitlines()):
        try:
            return json.loads(line)
        except ValueError:
            continue
    return None


def valid(store, app):
    if store not in TOOL or not ID_RULES[store].fullmatch(app):
        raise Trouble("That isn't a game Ember knows")
    return app


# ---------------------------------------------------------------- Signing in
def accounts():
    """The stores you're signed in to: {store: account name}."""
    return {store: str(name) for store, name in storage.read_json(ACCOUNTS).items() if store in TOOL}


def login_page(store):
    if store != "amazon":
        return LOGIN_PAGES[store]
    reply = ask("amazon", "auth", "--login", "--non-interactive")
    if not isinstance(reply, dict) or not str(reply.get("url")).startswith("https://amazon.com/ap/signin?"):
        raise Trouble("Amazon's sign-in page couldn't be prepared. Try again.")
    _amazon_login.clear()
    _amazon_login.update(reply)
    return reply["url"]


def find_code(store, pasted):
    found = CODES[store].search(pasted.strip())
    if not found:
        raise Trouble("There's no sign-in code in that. Copy everything, then try again.")
    return found[1]


def sign_in(store, pasted):
    """Finish signing in with what the website gave you. Returns the account's name."""
    code = find_code(store, pasted)
    if store == "epic":
        _run("epic", "auth", "--code", code)
        reply = ask("epic", "status", "--offline", "--json") or {}
        name = "" if "not logged in" in str(reply.get("account")) else str(reply.get("account") or "")
    elif store == "gog":
        reply = ask("gog", "auth", "--code", code) or {}
        name = _gog_name(reply["access_token"]) if reply.get("access_token") else ""
    else:
        if not _amazon_login:
            raise Trouble("Open the sign-in page from here first")
        _run("amazon", "register", "--code", code, "--client-id", _amazon_login["client_id"],
             "--code-verifier", _amazon_login["code_verifier"], "--serial", _amazon_login["serial"])
        reply = ask("amazon", "auth", "--status") or {}
        name = str(reply.get("Username") or "") if reply.get("LoggedIn") else ""
    if not name:
        raise Trouble("The store didn't accept that. The code only works once, so open the sign-in page again.")
    storage.write_json(ACCOUNTS, accounts() | {store: name[:80]})
    _amazon_login.clear()
    return name


def _gog(address, token, **params):
    return net.fetch_json(address, params=params or None, headers={"Authorization": f"Bearer {token}"})


def _gog_name(token):
    try:
        return str(_gog("https://embed.gog.com/userData.json", token).get("username") or "GOG account")
    except (OSError, ValueError):
        return "GOG account"


def sign_out(store):
    if store == "epic":
        _run("epic", "auth", "--delete")
    elif store == "amazon":
        _run("amazon", "auth", "--logout")
    else:
        GOG_LOGIN.unlink(missing_ok=True)
    storage.write_json(ACCOUNTS, {name: who for name, who in accounts().items() if name != store})
    storage.write_json(storage.STORE_LIBRARY, {
        name: games for name, games in storage.read_json(storage.STORE_LIBRARY).items() if name != store})


# ---------------------------------------------------------------- Your library
def _epic_library():
    for game in ask("epic", "list", "--json", timeout=900) or []:
        details = game.get("metadata") or {}
        other_store = ((details.get("customAttributes") or {}).get("ThirdPartyManagedApp") or {}).get("value")
        if other_store or "Windows" not in (game.get("asset_infos") or {}):
            continue  # these need the EA app or Ubisoft Connect, or only run on a Mac
        pictures = {p.get("type"): p.get("url") for p in details.get("keyImages") or []}
        yield game.get("app_name"), game.get("app_title"), pictures.get("DieselGameBoxTall"), pictures.get("DieselGameBox")


def _gog_library():
    login = ask("gog", "auth")
    if not login:
        raise Trouble("GOG has signed you out. Sign in again.")
    page = pages = 1
    while page <= min(pages, 100):
        reply = _gog("https://embed.gog.com/account/getFilteredProducts", login["access_token"], mediaType=1, page=page)
        pages, page = number(reply.get("totalPages")), page + 1
        for game in reply.get("products") or []:
            if (game.get("worksOn") or {}).get("Windows"):
                yield str(game.get("id")), game.get("title"), "", ""  # see gog_pictures


def gog_pictures(app):
    """GOG keeps its artwork in a separate, public list. Returns (cover, wide)."""
    game = net.fetch_json(f"https://gamesdb.gog.com/platforms/gog/external_releases/{valid('gog', app)}")["game"]
    return tuple(str((game.get(kind) or {}).get("url_format") or "").replace("{formatter}", "").replace("{ext}", "jpg")
                 for kind in ("vertical_cover", "horizontal_artwork"))


def _amazon_library():
    _run("amazon", "library", "sync", timeout=300)
    for game in ask("amazon", "library", "list", "--json") or []:
        product = game.get("product") or {}
        details = product.get("productDetail") or {}
        yield (product.get("id"), product.get("title"), details.get("iconUrl"),
               (details.get("details") or {}).get("backgroundUrl1"))


def library(store):
    """Fetch the games you own in one store and remember them. Returns how many."""
    finder = {"epic": _epic_library, "gog": _gog_library, "amazon": _amazon_library}[store]
    found = {}
    for app, name, cover, wide in finder():
        if isinstance(app, str) and ID_RULES[store].fullmatch(app) and isinstance(name, str) and name.strip():
            found[app] = {"name": name.strip()[:200], "cover": str(cover or ""), "wide": str(wide or "")}
    if not found and storage.read_json(storage.STORE_LIBRARY).get(store):
        raise Trouble("The store sent back an empty list, so Ember kept the old one. Try again later.")
    storage.write_json(storage.STORE_LIBRARY, storage.read_json(storage.STORE_LIBRARY) | {store: found})
    return len(found)


# ---------------------------------------------------------------- Installing
def details(store, app):
    """How big a game is, and what GOG calls its folder and version."""
    valid(store, app)
    if store == "epic":
        reply = (ask("epic", "info", app, "--json", timeout=180) or {}).get("manifest") or {}
        return {"download": number(reply.get("download_size")), "disk": number(reply.get("disk_size"))}
    if store == "amazon":
        size = number((ask("amazon", "install", app, "--info", "--json", timeout=180) or {}).get("download_size"))
        return {"download": size, "disk": size}
    reply = ask("gog", "info", app, "--platform", "windows", timeout=180) or {}
    sizes = reply.get("size") or {}
    parts = [sizes.get("*") or {}, sizes.get("en-US") or sizes.get("en") or {}]
    folder = str(reply.get("folder_name") or "")
    return {"download": sum(number(part.get("download_size")) for part in parts),
            "disk": sum(number(part.get("disk_size")) for part in parts),
            "folder": folder if folder and Path(folder).name == folder and folder != ".." else "",
            "version": str(reply.get("buildId") or "")}


def install_command(store, app, base, path=""):
    """Install into a folder, or update a game that's already at "path"."""
    valid(store, app)
    if store == "epic":
        return command("epic", *(("update", app, "--update-only") if path else ("install", app, "--base-path", base)),
                       "--skip-sdl", "--with-dlcs")
    if store == "gog":
        return command("gog", "update" if path else "download", app, "--platform", "windows",
                       "--path", path or base, "--with-dlcs", "--lang", "en-US")
    return command("amazon", *(("update", app) if path else ("install", app, "--base-path", base)))


def installed(store, app, path=""):
    """What the store's tool says about a finished install: {"path", "version", "size"}, or None."""
    if store == "epic":
        found = storage.read_json(FOLDER / "epic/installed.json").get(app) or {}
        found = {"path": found.get("install_path"), "version": found.get("version"), "size": found.get("install_size")}
    elif store == "amazon":
        games = storage.read_json(FOLDER / "amazon/nile/installed.json", list)
        found = next((game for game in games if game.get("id") == app), {})
    else:
        found = {"path": path if (Path(path) / f"goggame-{app}.info").is_file() else ""}
    if not found.get("path") or not Path(found["path"]).is_dir():
        return None
    return {"path": str(found["path"]), "version": str(found.get("version") or ""), "size": number(found.get("size"))}


PROGRESS = re.compile(r"= Progress: (\d+(?:\.\d+)?).*?ETA: (\d+):(\d\d):(\d\d)")
SPEED = re.compile(r"\+ Download\s+- (\d+(?:\.\d+)?) MiB/s")


def progress(line):
    """What one line of a tool's output says about a download. All three tools write it the same way."""
    if found := PROGRESS.search(line):
        hours, minutes, seconds = map(int, found.groups()[1:])
        return {"percent": min(100.0, float(found[1])), "left": hours * 3600 + minutes * 60 + seconds}
    if found := SPEED.search(line):
        return {"speed": float(found[1])}
    return {}


def updates(games):
    """Which installed games have a newer version. "games" is {(store, app): version}."""
    found, stores = [], {store for store, _ in games}
    if "epic" in stores:
        table = csv.DictReader(io.StringIO(_run("epic", "list-installed", "--check-updates", "--csv", timeout=300).stdout))
        found += [("epic", row["App name"]) for row in table if row.get("Update available") == "True"]
    if "amazon" in stores:
        found += [("amazon", app) for app in ask("amazon", "list-updates", "--json", timeout=300) or []]
    for (store, app), version in games.items():
        if store == "gog":
            newest = details("gog", app).get("version")
            if newest and version and newest != version:
                found.append((store, app))
    return [game for game in found if game in games]


def proton_shared(path):
    """Whether a folder is one Heroic installed. Checked here too, because deleting can't be undone."""
    return any(record.get("shared") and record.get("path") == str(path)
               for record in storage.read_json(storage.WINDOWS_GAMES).values() if isinstance(record, dict))


def uninstall(store, app, path):
    """Delete a game's files. Its Windows folder, where most saved games are, is kept."""
    valid(store, app)
    if proton_shared(path):
        raise Trouble("That game belongs to Heroic, so Ember won't delete it")
    if store == "epic":
        _run("epic", "uninstall", app, "--skip-uninstaller", timeout=600)
    elif store == "amazon":
        _run("amazon", "uninstall", app, timeout=600)
    else:
        folder = Path(path)
        # Only ever a real folder that GOG's own label says is this game.
        if folder.is_symlink() or len(folder.parts) < 4 or not (folder / f"goggame-{app}.info").is_file():
            raise Trouble("Ember couldn't be sure that folder is the game, so nothing was deleted")
        shutil.rmtree(folder)
        (FOLDER / "gog/heroic_gogdl/manifests" / app).unlink(missing_ok=True)
    if installed(store, app, path):
        raise Trouble("The game couldn't be removed. Close it, then try again.")


# ---------------------------------------------------------------- Playing
def play_command(record, run, words):
    """Start an installed game through its store's tool, which handles sign-in, and umu."""
    store, app, path = record["store"], valid(record["store"], record["app"]), record["path"]
    if not Path(path).is_dir():
        raise Trouble("The game's folder is missing. Is its drive connected?")
    # The store tools mix up a game's launch options with their own, so append.py adds them.
    extra = [sys.executable, str(storage.PACKAGE / "append.py"), json.dumps(words)] if words else []
    wrapper = ("--no-wine", "--wrapper", shlex.join([*extra, *run]))
    if store == "epic":
        offline = [] if net.reachable("account-public-service-prod03.ol.epicgames.com") else ["--offline"]
        return command("epic", "launch", app, "--skip-version-check", *offline, *wrapper)
    if store == "gog":
        return command("gog", "launch", path, app, "--platform", "windows", *wrapper)
    return command("amazon", "launch", *wrapper, app)
