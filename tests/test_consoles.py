"""Achievements from every launcher, and emulators."""

import json
import os
import time
from urllib.error import HTTPError

import pytest
from conftest import HOME, write
from PySide6.QtCore import QUrl
from test_screens import ember, wait  # noqa: F401 - a fixture

from ember import (
    achievements,
    art,
    emulators,
    launch,
    net,
    proton,
    runner,
    secrets,
    sources,
    storage,
    stores,
)
from ember.library import GameModel
from ember.sources import Game

ME = {"steam_id": "76561190000000000", "steam_api_key": "a" * 32}


@pytest.fixture(autouse=True)
def fresh():
    for file in (achievements.SAVED, emulators.FOLDERS):
        file.unlink(missing_ok=True)


# ---------------------------------------------------------------- Achievements
def steam_site(asked, private=False):
    def reply(url, params=None, headers=None, **_options):
        asked.append((url, params, headers))
        net.check(url)
        if "GetPlayerAchievements" in url:
            if private or params["appid"] != "620":
                raise HTTPError(url, 403 if private else 400, "no", {}, None)
            return json.dumps({"playerstats": {"achievements": [
                {"apiname": "A", "achieved": 1, "unlocktime": 5}, {"apiname": "B", "achieved": 0, "unlocktime": 0}]}}).encode()
        if "GetSchemaForGame" in url:
            pictures = {"icon": f"https://evil.example/{'a' * 40}.jpg", "icongray": f"https://x/{'b' * 40}.jpg"}
            return json.dumps({"game": {"availableGameStats": {"achievements": [
                {"name": "A", "displayName": "<b>First</b>", "description": "Do it", **pictures},
                {"name": "B", "displayName": "Second", "hidden": 1, **pictures}]}}}).encode()
        return b'{"achievementpercentages": {"achievements": [{"name": "A", "percent": "61.2"}, {"name": "B", "percent": 3.44}]}}'
    return reply


def test_steam(monkeypatch):
    asked = []
    monkeypatch.setattr(net, "fetch", steam_site(asked))
    first, second = achievements.steam(Game("steam", "620", "Portal 2"), ME)
    assert (first["name"], first["done"], first["when"], first["percent"]) == ("<b>First</b>", True, 5, 61.2)
    assert first["picture"] == f"{achievements.STEAM_PICTURES}/620/{'a' * 40}.jpg"  # never the address in the reply
    assert (second["name"], second["done"], second["text"], second["percent"]) == ("Second", False, "", 3.4)
    assert all(ME["steam_api_key"] not in f"{url}{params}" for url, params, _headers in asked)
    assert achievements.steam(Game("steam", "70", "None here"), ME) == []
    monkeypatch.setattr(net, "fetch", steam_site(asked, private=True))
    with pytest.raises(achievements.NotReady, match="private"):
        achievements.steam(Game("steam", "620", "Portal 2"), ME)
    with pytest.raises(achievements.NotReady, match="Sign in"):
        achievements.steam(Game("steam", "620", "Portal 2"), {"steam_id": "", "steam_api_key": ""})


def test_epic(monkeypatch):
    game = Game("epic", "Fern", "Alan Wake")
    monkeypatch.setattr(stores, "accounts", dict)
    with pytest.raises(achievements.NotReady):
        achievements.epic(game, ME)
    monkeypatch.setattr(stores, "accounts", lambda: {"epic": "me"})
    monkeypatch.setattr(stores, "ask", lambda *words, **_: words == ("epic", "achievements", "Fern", "--json") and {
        "completed": [{"display_name": "Lights", "description": "On", "unlocked": True, "xp": 25, "rarity": {"percent": 12.34},
                       "unlock_date": "2026-01-02 03:04:05+00:00", "icon_link": "https://x/y.png", "progress": 1.0}],
        "in_progress": [{"display_name": "Half", "progress": 0.5, "unlocked": False, "unlock_date": None}], "uninitiated": [], "hidden": None})
    done, half = achievements.epic(game, ME)
    assert done["done"] and done["when"] == 1767323045 and done["score"] == "25 XP" and done["percent"] == 12.3
    assert not half["done"] and half["progress"] == 0.5


def test_gog(monkeypatch):
    game, asked = Game("gog", "12345", "Unreal"), []
    monkeypatch.setattr(stores, "accounts", lambda: {"gog": "me"})
    with pytest.raises(achievements.NotReady, match="installed"):
        achievements.gog(game, ME)
    manifest = stores.FOLDER / "gog/heroic_gogdl/manifests/12345"
    storage.write_json(manifest, {"clientId": "55555555", "clientSecret": "c" * 64})
    monkeypatch.setattr(stores, "ask", lambda *_words, **_: {"access_token": "t", "user_id": "777777"})
    monkeypatch.setattr(net, "fetch", lambda url, **_: asked.append(net.check(url)) or json.dumps({"items": [
        {"name": "One", "description": "", "date_unlocked": "2026-01-02T03:04:05+0000", "image_url_unlocked": "https://images.gog.com/a.jpg",
         "image_url_locked": "b", "rarity": 40.0}]}).encode())
    found = achievements.gog(game, ME)
    assert found[0]["done"] and found[0]["when"] and found[0]["picture"].endswith("a.jpg") and asked == ["gameplay.gog.com"]
    storage.write_json(manifest, {"clientId": "5/../evil", "clientSecret": "c" * 64})
    with pytest.raises(achievements.NotReady):
        achievements.gog(game, ME)
    manifest.unlink()


def nexus_setup(helper, tmp_path):
    folder = tmp_path / "Forza"
    folder.mkdir(exist_ok=True)
    (folder / "MicrosoftGame.config").write_text('<?xml version="1.0"?><Game><TitleId>0x7B1A2C3D</TitleId></Game>')
    write(".config/xodus-nexus/launcher-state.json", json.dumps({"games": [5, {"id": "0a1b", "title": "Forza", "installState": "ready", "path": str(folder)}]}))
    write(".config/xodus-nexus/xodus-backends/current.json", json.dumps({"binaryPath": str(helper)}))


def test_nexus_uses_its_own_helper(tmp_path, monkeypatch):
    game = Game("nexus", "0a1b", "Forza")
    helper = HOME / ".config/xodus-nexus/xodus-backends/v1/xodus-cli"
    helper.parent.mkdir(parents=True, exist_ok=True)
    helper.write_text("""#!/usr/bin/env python3
import json, sys
assert sys.argv[1:] == ["achievements", str(0x7B1A2C3D), "--json"]
print(json.dumps({"schema": 1, "account": "x", "titleId": sys.argv[2], "partial": False, "items": [
  {"id": "1", "name": "Winner", "description": "Win", "state": "unlocked", "secret": False, "revoked": False, "gamerscore": 20,
   "progress": None, "unlockedAt": "2026-01-02T03:04:05.000Z", "iconUrl": "https://images-eds-ssl.xboxlive.com/i"},
  {"id": "2", "name": "Halfway", "description": "", "state": "in-progress", "secret": True, "revoked": False, "gamerscore": None,
   "progress": 40, "unlockedAt": None, "iconUrl": None}]}))""")
    helper.chmod(0o755)
    nexus_setup(helper, tmp_path)
    won, half = achievements.nexus(game, ME)
    assert won["done"] and won["score"] == "20 G" and won["when"] and won["picture"].startswith("https://images-eds-ssl")
    assert not half["done"] and half["progress"] == 0.4 and half["picture"] == ""
    # A changed file can't make Ember run some other program.
    other = tmp_path / "xodus-cli"
    other.write_text("#!/bin/sh\ntouch " + str(tmp_path / "ran"))
    other.chmod(0o755)
    for path in (other, helper.parent / "../../../../" / other.relative_to("/"), "/bin/sh", ""):
        nexus_setup(path, tmp_path)
        with pytest.raises(achievements.NotReady):
            achievements.nexus(game, ME)
    assert not (tmp_path / "ran").exists()


def test_the_page(ember, monkeypatch):  # noqa: F811
    asked = []
    monkeypatch.setattr(net, "fetch", steam_site(asked))
    monkeypatch.setattr(art, "remember", lambda address: address[-8:-4])
    ember._settings["steam_id"], ember._keys = ME["steam_id"], {"steam_api_key": ME["steam_api_key"]}
    page = ember._achievements
    page.choose("steam-620")
    assert wait(lambda: page._detail()["total"] == 2) and page._detail()["done"] == 1
    assert ember.details("steam-620")["achievements"] == "1 of 2"
    assert next(row for row in page._games() if row["key"] == "steam-620")["share"] == 0.5
    assert page._pictures == {}
    page.picture(page._detail()["list"][0]["picture"])  # only when it comes into view
    assert wait(lambda: len(page._pictures) == 1)
    page.choose("steam-620")
    assert sum("steampowered.com/ISteam" in url for url, *_ in asked) == 3  # asked once, not again
    page.choose("steam-nope")
    assert page._detail()["game"] == {}


def test_steam_starts_hidden_only_when_it_is_not_open_yet(monkeypatch, tmp_path):
    monkeypatch.setattr(launch, "HOME", tmp_path)
    game = Game("steam", "620", "x")
    assert launch.command_for(game, quietly=True) == ["steam", "-silent", "steam://rungameid/620"]
    (tmp_path / ".steam").mkdir()
    for number in ("evil", "999999999", str(os.getpid())):  # damaged, gone, or some other program
        (tmp_path / ".steam/steam.pid").write_text(number)
        assert "-silent" in launch.command_for(game, quietly=True)
    monkeypatch.setattr(launch, "_steam_is_open", lambda: True)
    assert launch.command_for(game, quietly=True) == ["steam", "steam://rungameid/620"]


def test_every_console_has_a_guide(monkeypatch):
    monkeypatch.setattr(emulators, "program", lambda _name: None)
    for console, about in emulators.CONSOLES.items():
        steps = emulators.guide(console)
        assert not steps[0]["done"] and steps[0]["link"] != "get:duckstation"
        if steps[0]["button"]:
            launch.page(steps[0]["link"])  # a link Ember knows how to open
        else:  # it isn't in the app store, so say where the real one is
            assert emulators.EMULATORS[emulators._easiest(console)].home in steps[0]["text"]
            with pytest.raises(ValueError):
                launch.page(steps[0]["link"])
        assert (len(steps) == 6) == (emulators._easiest(console) == "retroarch")
        assert emulators._easiest(console) != "retroarch" or about.part
    monkeypatch.setattr(emulators, "program", lambda name: [name])
    monkeypatch.setattr(emulators, "core", lambda _console: "x.so")
    steps = emulators.guide("snes", "/games/snes", 3)
    assert [step["done"] for step in steps] == [True, True, True, True, False, False] and "3 games" in steps[3]["text"]
    assert any(step["link"] == "system" for step in emulators.guide("saturn"))


def test_switch_games_without_updates_and_add_ons(tmp_path):
    for name in ("Hades [0100535012974000][v0].nsp", "Hades [0100535012974800][v1].nsp", "Hades DLC [0100535012975001].nsp", "Celeste.xci"):
        (tmp_path / name).touch()
    assert {emulators.title(name) for name, _file in emulators._files("switch", tmp_path)} == {"Hades", "Celeste"}


def test_an_emulator_that_is_not_in_the_app_store(monkeypatch, tmp_path):
    monkeypatch.setattr(emulators, "APP_FOLDERS", (tmp_path,))
    monkeypatch.setattr(emulators.shutil, "which", lambda _name: None)
    monkeypatch.setattr(emulators, "flatpak_installed", lambda _name: True)  # an empty name must not count
    file = tmp_path / "lichii-123-x86_64.AppImage"
    file.touch(0o644)
    assert emulators.program("lichii") is None  # it can't be run yet
    file.chmod(0o755)
    assert emulators.program("lichii") == [str(file)]


def test_sorting_achievements():
    def entry(name, done, when, percent, score=""):
        return achievements._entry(name, "", done, when, "", percent, score)

    found = [entry("a", True, 5, 50, "10 XP"), entry("b", True, 9, 2, "90 XP"), entry("c", False, 0, None), entry("d", False, 0, 80, "5 XP")]
    orders = {name: "".join(item["name"] for item in sorted(found, key=order)) for name, order in achievements.ORDERS.items()}
    assert orders == {"new": "bacd", "old": "abcd", "rare": "badc", "common": "dabc", "score": "badc"}


def test_a_growing_list_keeps_its_place():
    model, events = GameModel(), []
    model.modelReset.connect(lambda: events.append("reset"))
    model.rowsInserted.connect(lambda _parent, first, _last: events.append(first))
    rows = [{"key": key} for key in "bd"]
    model.show(rows)
    model.show([{"key": key} for key in "abcde"])
    assert events == ["reset", 0, 2, 4] and [row["key"] for row in model.rows] == list("abcde")
    model.show([{"key": key} for key in "ba"])
    assert events[-1] == "reset" and len(model.rows) == 2


# ---------------------------------------------------------------- Steam opens in Steam
def test_steam_pages_open_in_the_steam_app(monkeypatch):
    monkeypatch.setattr(launch.shutil, "which", lambda name: "/usr/bin/steam" if name == "steam" else None)
    assert launch.page("https://store.steampowered.com/") == ["steam", "steam://openurl/https://store.steampowered.com/"]
    assert launch.page("https://store.steampowered.com/app/620") == ["steam", "steam://openurl/https://store.steampowered.com/app/620"]
    assert launch.page("https://www.gog.com/en/")[0] == "xdg-open"
    monkeypatch.setattr(launch.shutil, "which", lambda _name: None)
    assert launch.page("https://store.steampowered.com/")[0] == "xdg-open"  # no Steam app, so your browser
    for link in ("steam://run/620", "steam://openurl/https://evil.example", "open:evil", "get:../x", "open:"):
        with pytest.raises(ValueError):
            launch.page(link)


# ---------------------------------------------------------------- Emulators
@pytest.fixture
def games(tmp_path, monkeypatch):
    for name in ("snes/Legend of Zelda, The - A Link to the Past (Europe) (Rev 1).sfc", "snes/notes.txt", "snes/Super_Metroid [!].smc",
                 "ps1/Final Fantasy VII (Disc 1).chd", "ps1/Final Fantasy VII (Disc 2).chd", "ps1/Ridge Racer.cue", "ps1/Ridge Racer.bin",
                 "ps1/Parasite Eve (Disc 1).cue", "ps1/Parasite Eve.m3u", "PS3/Demo/PS3_GAME/USRDIR/EBOOT.BIN", "holiday photos/x.iso",
                 "GameCube/-b; rm -rf $(HOME).iso"):
        file = tmp_path / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text("game")
    apps = {"pcsx2-qt", "dolphin-emu"}
    monkeypatch.setattr(emulators.shutil, "which", lambda name: f"/usr/bin/{name}" if name in apps else None)
    monkeypatch.setattr(emulators, "flatpak_installed", lambda name: name == "org.libretro.RetroArch")
    return tmp_path


def test_finding_console_games(ember, games):  # noqa: F811
    ember._emulators.chooseAll(QUrl.fromLocalFile(str(games)))
    assert set(emulators.load()) == {"snes", "ps1", "ps3", "gc"}
    names = sorted((console, name) for console, name, _file in emulators.files().values())
    assert names == [("gc", "-b; rm -rf $"), ("ps1", "Final Fantasy VII"), ("ps1", "Parasite Eve"), ("ps1", "Ridge Racer"),
                     ("ps3", "Demo"), ("snes", "Super Metroid"), ("snes", "The Legend of Zelda: A Link to the Past")]
    assert wait(lambda: any(game.store == "emulated" for game in ember.games()))
    row = next(row for row in ember._model.rows if row["name"] == "Demo")
    assert row["storeName"] == "PlayStation 3" and row["installed"]
    ember._emulators.choose("ps2", QUrl.fromLocalFile("/"))
    assert "ps2" not in emulators.load()  # far too much to look through
    ember._emulators.remove("snes")
    assert "snes" not in emulators.load() and (games / "snes/notes.txt").is_file()


def test_starting_console_games(games):
    storage.write_json(emulators.FOLDERS, {name: {"folder": str(games / folder), "player": "evil"} for name, folder in
                                           (("snes", "snes"), ("gc", "GameCube"), ("ps3", "PS3"))})
    found = {console: game_id for game_id, (console, _name, _file) in emulators.files().items()}
    awkward = str(games / "GameCube/-b; rm -rf $(HOME).iso")
    assert emulators.command(found["gc"]) == ["/usr/bin/dolphin-emu", "-b", "-e", awkward]  # one word, never a command
    with pytest.raises(ValueError, match="Super Nintendo|SNES"):
        emulators.command(found["snes"])  # RetroArch is here, but not its SNES part
    write(".var/app/org.libretro.RetroArch/config/retroarch/cores/snes9x_libretro.so", "")
    command = emulators.command(found["snes"])
    assert command[:4] == ["flatpak", "run", f"--filesystem={games / 'snes'}:ro", "org.libretro.RetroArch"]
    assert command[4:6] == ["-f", "-L"] and command[6].endswith("snes9x_libretro.so")
    with pytest.raises(ValueError):
        emulators.command(found["ps3"])
    with pytest.raises(ValueError):
        emulators.command("0" * 12)
    assert launch.command_for(Game("emulated", found["gc"], "x")) == launch.helper("emulate", found["gc"])
    assert launch.page("open:pcsx2") == ["/usr/bin/pcsx2-qt"]
    assert launch.page("get:rpcs3") == ["xdg-open", "appstream://net.rpcs3.RPCS3"]


def test_time_with_an_emulator_is_counted(games, monkeypatch):
    storage.write_json(emulators.FOLDERS, {"gc": {"folder": str(games / "GameCube"), "player": ""}})
    game_id = next(iter(emulators.files()))
    monkeypatch.setattr(emulators, "command", lambda _id: ["sh", "-c", "echo hello $EMBER_EMULATOR; sleep 0.3"])
    clock = iter((1000, 1600, 1600, 1600))
    monkeypatch.setattr(runner.time, "time", lambda: next(clock, 1600))
    assert runner.main("emulate", game_id) == 0
    assert "hello 1" in proton.read_log(f"emulated-{game_id}")
    assert next(iter(emulators.games()))["minutes"] == 10


def test_old_saved_lists_are_tidied():
    record = {"at": time.time(), "done": 1, "total": 1, "list": [{"name": "Old kind"}]}
    assert not achievements._worth_keeping("steam-620", record)
    assert sources.ID_RULES["emulated"].fullmatch("0" * 12)
