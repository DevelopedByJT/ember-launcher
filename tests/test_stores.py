"""Epic, GOG and Amazon, the download queue, and backups. Uses the stand-ins in pretend_tools.py."""

import json
import os
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import pretend_tools
import pytest
from test_ember import picture
from test_screens import ember, wait  # noqa: F401 - "ember" is a fixture
from test_windows import UMU

from ember import backup, launch, net, proton, saves, sources, storage, stores, tools

EPIC_CODE = json.dumps({"redirectUrl": "x", "authorizationCode": "a1" * 16, "sid": None})


@pytest.fixture
def shop(tmp_path, monkeypatch):
    """Clean accounts, stand-in tools, and a folder to install into."""
    shutil.rmtree(stores.FOLDER, ignore_errors=True)
    for file in (storage.STORE_LIBRARY, storage.WINDOWS_GAMES):
        storage.write_json(file, {})
    storage.write_json(storage.DATA / "downloads.json", [])
    pretend_tools.install()
    folder = tmp_path / "bin"
    folder.mkdir()
    (folder / "umu-run").write_text(UMU)
    (folder / "umu-run").chmod(0o755)
    monkeypatch.setenv("PATH", f"{folder}:{os.environ['PATH']}")
    monkeypatch.setattr(proton, "playing_anything", lambda: False)
    return tmp_path


@pytest.fixture
def signed_in(shop):
    stores.sign_in("epic", EPIC_CODE)
    stores.library("epic")
    return shop


# ------------------------------------------------------------ Signing in
@pytest.mark.parametrize("store,pasted,code", [
    ("epic", EPIC_CODE, "a1" * 16),
    ("epic", "a1" * 16, "a1" * 16),
    ("gog", f"https://embed.gog.com/on_login_success?origin=client&code={'x_-9' * 30}", "x_-9" * 30),
    ("amazon", "https://www.amazon.com/?openid.assoc_handle=y&openid.oa2.authorization_code=ANabcDEF123456&openid.mode=id", "ANabcDEF123456"),
])
def test_codes_are_found_in_what_you_paste(store, pasted, code):
    assert stores.find_code(store, f"  {pasted}\n") == code


@pytest.mark.parametrize("pasted", ["", "hello", "--delete", "https://www.epicgames.com/", "a1; rm -rf ~"])
def test_anything_else_is_refused(pasted):
    for store in stores.TOOL:
        with pytest.raises(tools.Trouble):
            stores.find_code(store, pasted)


def test_sign_in_library_and_sign_out(shop, monkeypatch):
    with pytest.raises(tools.Trouble):
        stores.sign_in("epic", "0" * 32)
    assert stores.accounts() == {}
    assert stores.sign_in("epic", EPIC_CODE) == "PlayerEpic"
    assert stores.library("epic") == 2  # not the odd one, and not the one that needs the EA app
    owned = {game.key: game for game in sources.scan()[0]}
    assert owned["epic-Quail"].name == "Control" and not owned["epic-Quail"].installed and owned["epic-Quail"].ours
    monkeypatch.setattr(net, "fetch_json", lambda url, **_: {
        "username": "PlayerGOG", "totalPages": 1, "products": [
            {"id": 77, "title": "The Witcher", "worksOn": {"Windows": True}}, {"id": 78, "title": "Mac only", "worksOn": {}}]})
    assert stores.sign_in("gog", "c" * 60) == "PlayerGOG" and stores.library("gog") == 1
    assert stores.login_page("amazon").startswith("https://amazon.com/ap/signin?")
    assert stores.sign_in("amazon", "ANabcDEF123456") == "PlayerAmazon" and stores.library("amazon") == 1
    assert set(stores.accounts()) == {"epic", "gog", "amazon"}
    for store in stores.TOOL:
        stores.sign_out(store)
    assert stores.accounts() == {} and storage.read_json(storage.STORE_LIBRARY) == {}


def test_a_game_already_in_heroic_stays_with_heroic(signed_in):
    storage.write_json(storage.STORE_LIBRARY, {"epic": {"Fern": {"name": "Alan Wake"}}})
    game = next(game for game in sources.scan()[0] if game.key == "epic-Fern")
    assert game.installed and not game.ours


# ------------------------------------------------------------ Installing, playing, updating, removing
def install(store, app, base):
    command = stores.install_command(store, app, str(base))
    subprocess.run(command, env=stores.environment(), capture_output=True, check=True)


def test_ids_can_never_be_options():
    for app in ("--delete", "-x", "a b", "../x", ""):
        with pytest.raises(tools.Trouble):
            stores.install_command("epic", app, "/tmp")


@pytest.mark.parametrize("store,app,options", [("epic", "Quail", ""), ("gog", "77", '-high "two words"'), ("amazon", "amzn1.adg.product.x1", "-windowed")])
def test_an_installed_game_runs_through_umu(shop, store, app, options):
    install(store, app, shop / "Games")
    found = stores.installed(store, app, str(shop / "Games/The Witcher"))
    assert Path(found["path"]).is_dir()
    proton.add_from_store(store, app, "My: Game", found, str(shop / "Games"))
    game_id = sources.slot(f"{store}-{app}")
    proton.change(game_id, arguments=options)
    game = next(game for game in sources.scan()[0] if game.key == f"{store}-{app}")
    assert game.installed and game.ours
    assert launch.command_for(game)[-2:] == ["play", game_id]
    subprocess.run([sys.executable, "-m", "ember.runner", "play", game_id], cwd=storage.PACKAGE.parent, timeout=30, check=True)
    log = proton.read_log(game_id)
    wanted = {"": "", '-high "two words"': " -high two words", "-windowed": " -windowed"}[options]
    assert f"args: {found['path']}/Game.exe -from-store -AUTH_PASSWORD=(hidden){wanted}" in log
    assert "topsecret" not in log and f"prefix: {proton.load()[game_id]['folder']}" in log


def test_progress_is_read_from_all_three_tools():
    epic = "[DLManager] INFO: = Progress: 12.34% (5/40), Running for 00:01:00, ETA: 01:02:03"
    gog = "[PROGRESS] INFO: = Progress: 99.90 5/40, Running for: 00:01:00, ETA: 00:00:05"
    assert stores.progress(epic) == {"percent": 12.34, "left": 3723}
    assert stores.progress(gog) == {"percent": 99.9, "left": 5}
    assert stores.progress("INFO:  + Download\t- 45.67 MiB/s (raw) / 80.00 MiB/s") == {"speed": 45.67}
    assert stores.progress("something else") == {}


def test_only_the_game_itself_is_ever_deleted(shop):
    precious = shop / "a/b/c"
    precious.mkdir(parents=True)
    (precious / "photo.jpg").write_text("me")
    with pytest.raises(tools.Trouble):
        stores.uninstall("gog", "77", str(precious))
    (shop / "link").symlink_to(precious)
    (precious / "goggame-77.info").write_text("{}")
    with pytest.raises(tools.Trouble):
        stores.uninstall("gog", "77", str(shop / "link"))
    assert (precious / "photo.jpg").exists()


def test_odd_folder_names_from_gog_are_ignored(shop, monkeypatch):
    monkeypatch.setenv("PRETEND_FOLDER", "../../evil")
    assert stores.details("gog", "77")["folder"] == ""


# ------------------------------------------------------------ The queue
def queue(ember, key):
    return next((item for item in ember._downloads._list() if item["key"] == key), {})


def test_the_queue_downloads_updates_and_removes(signed_in, ember, monkeypatch):  # noqa: F811
    ember._settings["windows_folder"] = str(signed_in / "Games")
    monkeypatch.setenv("PRETEND_SIZE", "1000")
    asked = []
    ember._downloads.askInstall.connect(asked.append)
    ember.play("epic-Quail")
    assert asked == ["epic-Quail"]
    ember._downloads.install("epic-Quail")
    ember._downloads.install("epic-Sugar")
    ember._downloads.install("steam-620")  # not something Ember installs
    assert wait(lambda: queue(ember, "epic-Quail")["state"] == "done" and queue(ember, "epic-Sugar")["state"] == "failed")
    assert "cannot proceed" in queue(ember, "epic-Sugar")["words"]
    assert wait(lambda: ember.details("epic-Quail").get("installed"))
    ember._downloads.checkUpdates()
    assert wait(lambda: [game["key"] for game in ember._downloads._update_list()] == ["epic-Quail"])
    ember._downloads.update("epic-Quail")
    assert wait(lambda: proton.load()[sources.slot("epic-Quail")]["version"] == "2" and not ember._downloads._active)
    windows_folder = proton.load()[sources.slot("epic-Quail")]["folder"]
    ember._downloads.uninstall("epic-Quail")
    assert wait(lambda: ember.details("epic-Quail").get("installed") is False)
    assert not (signed_in / "Games/Quail").exists() and Path(windows_folder).is_dir()


def test_pausing_waiting_for_games_and_a_full_drive(signed_in, ember, monkeypatch):  # noqa: F811
    downloads = ember._downloads
    ember._settings["windows_folder"] = str(signed_in / "Games")
    monkeypatch.setenv("PRETEND_SIZE", "900000000000000")
    downloads.install("epic-Quail")
    assert wait(lambda: queue(ember, "epic-Quail")["state"] == "failed") and "free there" in queue(ember, "epic-Quail")["words"]
    monkeypatch.setenv("PRETEND_SIZE", "1000")
    monkeypatch.setenv("PRETEND_STEPS", "400")
    monkeypatch.setenv("PRETEND_WAIT", "0.05")
    downloads.resume("epic-Quail")
    assert wait(lambda: queue(ember, "epic-Quail")["percent"] > 0 and "MB/s" in queue(ember, "epic-Quail")["words"])
    downloads.pause("epic-Quail")
    assert wait(lambda: not downloads._active) and queue(ember, "epic-Quail")["state"] == "paused"
    downloads.resume("epic-Quail")
    assert wait(lambda: downloads._process)
    monkeypatch.setattr(proton, "playing_anything", lambda: True)  # you start a game
    downloads._look_for_games()
    assert wait(lambda: not downloads._active) and "finish playing" in queue(ember, "epic-Quail")["words"]
    monkeypatch.setattr(proton, "playing_anything", lambda: False)
    monkeypatch.setenv("PRETEND_STEPS", "2")
    downloads._look_for_games()
    assert wait(lambda: queue(ember, "epic-Quail")["state"] == "done")


def test_the_queue_survives_closing_ember(signed_in, ember, monkeypatch):  # noqa: F811
    ember._settings["windows_folder"] = str(signed_in / "Games")
    monkeypatch.setenv("PRETEND_SIZE", "1000")
    monkeypatch.setenv("PRETEND_STEPS", "400")
    monkeypatch.setenv("PRETEND_WAIT", "0.05")
    ember._downloads.install("epic-Quail")
    assert wait(lambda: ember._downloads._process)
    process = ember._downloads._process
    ember._downloads.close()
    assert process.poll() is not None
    assert [item["key"] for item in storage.read_json(storage.DATA / "downloads.json", list)] == ["epic-Quail"]


# ------------------------------------------------------------ Save backups
def test_saves_are_copied_and_put_back(shop):
    place = shop / "Backups"
    assert saves.title(place, "Hades") == "Hades" and saves.title(place, "Unknown Thing") == ""
    assert saves.back_up(place, ["Hades"]) == (1, 3)
    (first,) = saves.backups(place, "Hades")
    saves.restore(place, "Hades", first["id"])
    assert len(saves.backups(place, "Hades")) == 2  # your current saves were copied first
    for bad in ("--force", "../x", "backup-1.zip; rm"):
        with pytest.raises(tools.Trouble):
            saves.restore(place, "Hades", bad)
    assert saves.used(place) == 8


def test_every_game_folder_is_searched_for_saves(signed_in):
    install("epic", "Quail", signed_in / "Games")
    proton.add_from_store("epic", "Quail", "Control", stores.installed("epic", "Quail"), str(signed_in / "Games"))
    saves._write_settings(signed_in)
    roots = {(root["path"], root["store"]) for root in storage.read_json(saves.SETTINGS / "config.yaml")["roots"]}
    record = proton.load()[sources.slot("epic-Quail")]
    assert {(record["folder"], "otherWine"), (str(signed_in / "Games"), "other")} <= roots


# ------------------------------------------------------------ Ember's own settings
def test_settings_backup_and_restore(shop):
    storage.write_json(storage.SETTINGS, {"text_size": 1.2})
    storage.write_json(storage.COLLECTIONS, {"Favourites": ["steam-620"]})
    storage.write_bytes(storage.ART / "custom/steam-620/cover", picture())
    path = backup.save(shop)
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
    assert "settings.json" in names and "art/steam-620/cover" in names
    assert not any("store" in name or "auth" in name for name in names)  # no sign-ins
    storage.write_json(storage.SETTINGS, {})
    (storage.ART / "custom/steam-620/cover").unlink()
    backup.restore(path)
    assert storage.read_json(storage.SETTINGS) == {"text_size": 1.2} and (storage.ART / "custom/steam-620/cover").is_file()


def test_a_bad_settings_file_changes_nothing(shop):
    storage.write_json(storage.SETTINGS, {"text_size": 1.1})
    for name, entries in {"a.zip": {"readme.txt": "x"}, "b.zip": {"settings.json": "{}", "art/x/cover": "not a picture"}}.items():
        with zipfile.ZipFile(shop / name, "w") as archive:
            for entry, text in entries.items():
                archive.writestr(entry, text)
        with pytest.raises(ValueError):
            backup.restore(shop / name)
    (shop / "c.zip").write_text("nonsense")
    with pytest.raises(tools.Trouble):
        backup.restore(shop / "c.zip")
    assert storage.read_json(storage.SETTINGS) == {"text_size": 1.1}
    for odd in ("../../.bashrc", "art/../../x/cover", "/etc/passwd", "played/../x.json"):
        assert backup._target(odd) is None


def test_running_games_are_noticed(shop, monkeypatch):
    monkeypatch.undo()
    assert not proton.playing_anything()
    game = subprocess.Popen(["sleep", "20"], env={**os.environ, "HEROIC_APP_NAME": "Quail"})
    time.sleep(0.1)
    try:
        assert proton.playing_anything()
    finally:
        game.kill()
        game.wait()
