"""Bringing games in from Heroic, handing them back, problem reports and weekly copies."""

import json
import os
import time

import pytest
from conftest import HOME, write
from test_screens import ember, wait  # noqa: F401 - a fixture

from ember import app as main
from ember import backup, heroic, proton, report, sources, storage, stores
from ember.sources import slot

ROOT = ".var/app/com.heroicgameslauncher.hgl/config/heroic/"
GAMES = HOME / "HeroicGames"
PREFIX = HOME / "HeroicPrefixes"


def snapshot(*folders):
    """Every file and link Heroic has, to prove that nothing of its was touched."""
    return {str(path): (os.readlink(path) if path.is_symlink() else path.read_bytes(), path.lstat().st_mtime_ns)
            for folder in folders for path in folder.rglob("*") if path.is_symlink() or path.is_file()}


@pytest.fixture
def library():
    """Heroic with one game of each kind, and Ember signed in to all three stores."""
    kept = {path: path.read_bytes() for path in (HOME / ROOT).rglob("*") if path.is_file()}
    kept |= {path: path.read_bytes() if path.is_file() else None for path in (stores.ACCOUNTS, storage.STORE_LIBRARY, storage.WINDOWS_GAMES)}
    for name in ("Quail", "Linux", "EaGame", "Amber"):
        (GAMES / name).mkdir(parents=True, exist_ok=True)
        (GAMES / name / "game.exe").write_text("MZ")
    (GAMES / "Gog").mkdir(exist_ok=True)
    (GAMES / "Gog/goggame-777.info").write_text("{}")
    epic = {name: {"app_name": name, "title": title, "version": "1.2", "install_path": str(GAMES / name), "install_size": 5_000_000_000,
                   "platform": "Windows", "save_path": str(PREFIX / "Quail/pfx/drive_c/save"), "executable": "game.exe"}
            for name, title in (("Quail", "Alan Wake"), ("EaGame", "Needs EA"))}
    epic["QuailDlc"] = {**epic["Quail"], "app_name": "QuailDlc", "title": "The Signal", "is_dlc": True}
    epic["Other"] = {**epic["Quail"], "app_name": "Other", "title": "On another drive", "install_path": "/mnt/gone"}
    write(ROOT + "legendaryConfig/legendary/installed.json", json.dumps(epic))
    write(ROOT + "legendaryConfig/legendary/manifests/Quail_Windows_1.2.manifest", "manifest")
    write(ROOT + "legendaryConfig/legendary/metadata/Quail.json", '{"app_name": "Quail"}')
    write(ROOT + "legendaryConfig/legendary/metadata/EaGame.json", '{"metadata": {"customAttributes": {"ThirdPartyManagedApp": {"value": "x"}}}}')
    write(ROOT + "gog_store/installed.json", json.dumps({"installed": [
        {"appName": "777", "platform": "windows", "install_path": str(GAMES / "Gog"), "buildId": "55", "install_size_bytes": 900},
        {"appName": "778", "platform": "linux", "install_path": str(GAMES / "Linux")}]}))
    write(ROOT + "store_cache/gog_library.json", json.dumps({"games": [{"app_name": "777", "title": "Unreal"}, {"app_name": "778", "title": "Tux"}]}))
    write(ROOT + "gogdlConfig/heroic_gogdl/manifests/777", "{}")
    write(ROOT + "nile_config/nile/installed.json", json.dumps([{"id": "Amber.1", "version": "v9", "path": str(GAMES / "Amber"), "size": 100}]))
    write(ROOT + "nile_config/nile/manifests/Amber.1.raw", "raw")
    write(ROOT + "store_cache/nile_library.json", json.dumps({"library": [{"app_name": "Amber.1", "title": "Amber"}]}))
    write(ROOT + "store/timestamp.json", json.dumps({"Quail": {"totalPlayed": 300, "lastPlayed": "2026-12-01T10:00:00.000Z"}}))
    write(ROOT + "GamesConfig/Quail.json", json.dumps({"Quail": {"winePrefix": "~/HeroicPrefixes/Quail", "launcherArgs": "-dx11",
                                                                "wineVersion": {"bin": "/nowhere/proton", "type": "proton"}}}))
    save = PREFIX / "Quail/pfx/drive_c/users/steamuser/Saved Games/one.sav"
    save.parent.mkdir(parents=True, exist_ok=True)
    save.write_text("chapter 5")
    (PREFIX / "Quail/pfx/drive_c/users/steamuser/Temp").mkdir(exist_ok=True)
    (PREFIX / "Quail/pfx/drive_c/users/steamuser/Temp/junk").write_text("x")
    (PREFIX / "Quail/pfx/user.reg").write_text("registry")
    (PREFIX / "Quail/version").write_text("GE-Proton10-1")
    for link, aim in (("inside", PREFIX / "Quail/pfx/drive_c/users/steamuser"), ("outside", "/etc/hostname"), ("near", "users")):
        path = PREFIX / "Quail/pfx/drive_c" / link
        path.is_symlink() or path.symlink_to(aim)
    storage.write_json(stores.ACCOUNTS, {"epic": "J", "gog": "J", "amazon": "J"})
    owned = {"epic": {"Quail": {"name": "Alan Wake"}, "Other": {"name": "x"}}, "gog": {"777": {"name": "Unreal"}}, "amazon": {"Amber.1": {"name": "Amber"}}}
    storage.write_json(storage.STORE_LIBRARY, owned)
    storage.write_json(storage.WINDOWS_GAMES, {})
    yield
    for path, data in kept.items():
        path.write_bytes(data) if data is not None else path.unlink(missing_ok=True)


def test_games_that_cannot_move_say_why(library):
    why = {game.name: problem for _root, game, problem in heroic.games()}
    assert [name for name, problem in why.items() if not problem] == ["Alan Wake", "Amber", "Unreal"]
    assert "drive" in why["On another drive"] and "Linux" in why["Tux"] and "EA app" in why["Needs EA"]
    storage.write_json(stores.ACCOUNTS, {})
    assert all(problem.startswith(("Sign in", "Its folder")) for _root, _game, problem in heroic.games())


def test_an_epic_game_comes_in_with_its_saves(library, tmp_path):
    before = snapshot(HOME / ROOT, GAMES, PREFIX)
    assert heroic.bring("epic-Quail", str(tmp_path)) is True
    assert snapshot(HOME / ROOT, GAMES, PREFIX) == before  # Heroic's files are exactly as they were
    record = proton.load()[slot("epic-Quail")]
    folder = tmp_path / "Windows folders" / record["folder"].rsplit("/", 1)[1]
    assert record["path"] == str(GAMES / "Quail") and record["shared"] and record["arguments"] == "-dx11" and record["proton"] == ""
    assert (folder / "drive_c/users/steamuser/Saved Games/one.sav").read_text() == "chapter 5"
    assert (folder / "user.reg").is_file() and (folder / "version").is_file() and not (folder / "pfx").exists()
    assert not (folder / "drive_c/users/steamuser/Temp").exists()
    assert (folder / "drive_c/inside").resolve() == folder / "drive_c/users/steamuser"  # not Heroic's
    assert os.readlink(folder / "drive_c/outside") == "/etc/hostname" and os.readlink(folder / "drive_c/near") == "users"
    notes = storage.read_json(stores.FOLDER / "epic/installed.json")
    assert set(notes) >= {"Quail", "QuailDlc"} and notes["Quail"]["save_path"] is None and "Other" not in notes
    assert (stores.FOLDER / "epic/manifests/Quail_Windows_1.2.manifest").is_file()
    assert stores.installed("epic", "Quail")["path"] == str(GAMES / "Quail")
    game = next(game for game in sources.scan()[0] if game.key == "epic-Quail")
    assert game.ours and game.shared and game.minutes == 300
    assert "epic-Quail" not in {game.key for _root, game, _problem in heroic.games()}


def test_newer_saves_in_ember_are_never_replaced(library, tmp_path):
    heroic.bring("epic-Quail", str(tmp_path))
    save = next(tmp_path.rglob("one.sav"))
    save.write_text("chapter 9")
    heroic.hand_back("epic-Quail")
    assert save.is_file() and (GAMES / "Quail/game.exe").is_file()
    assert "Quail" not in storage.read_json(stores.FOLDER / "epic/installed.json")
    assert not next(game for game in sources.scan()[0] if game.key == "epic-Quail").ours  # back with Heroic
    assert heroic.bring("epic-Quail", str(tmp_path)) is True
    assert save.read_text() == "chapter 9"


def test_gog_and_amazon_games_come_in(library, tmp_path):
    assert heroic.bring("gog-777", str(tmp_path)) is False  # Heroic has no Windows folder for it
    assert heroic.bring("amazon-Amber.1", str(tmp_path)) is False
    records = proton.load()
    assert records[slot("gog-777")]["version"] == "55" and records[slot("gog-777")]["size"] == 900
    assert (stores.FOLDER / "gog/heroic_gogdl/manifests/777").is_file()
    assert stores.installed("amazon", "Amber.1") == {"path": str(GAMES / "Amber"), "version": "v9", "size": 100}
    heroic.hand_back("amazon-Amber.1")
    assert stores.installed("amazon", "Amber.1") is None and (GAMES / "Amber/game.exe").is_file()


def test_ember_never_deletes_a_game_that_is_heroics(library, tmp_path):
    heroic.bring("gog-777", str(tmp_path))
    with pytest.raises(ValueError, match="belongs to Heroic"):
        stores.uninstall("gog", "777", str(GAMES / "Gog"))
    assert (GAMES / "Gog/goggame-777.info").is_file()
    with pytest.raises(ValueError, match="didn't come"):
        heroic.hand_back("gog-999")


def test_a_failed_copy_leaves_nothing_behind(library, tmp_path, monkeypatch):
    monkeypatch.setattr(heroic.saves, "room", lambda _folder: (1, 1))
    with pytest.raises(ValueError, match="free there"):
        heroic.bring("epic-Quail", str(tmp_path))
    monkeypatch.undo()

    def broken(*_args, **_words):
        raise OSError("disk trouble")

    monkeypatch.setattr(heroic.shutil, "copytree", broken)
    with pytest.raises(ValueError, match="couldn't be copied"):
        heroic.bring("epic-Quail", str(tmp_path))
    assert not list(tmp_path.rglob("*.part")) and not proton.load()[slot("epic-Quail")]["path"]
    assert not next(game for game in sources.scan()[0] if game.key == "epic-Quail").ours


def test_bringing_in_from_the_screen(library, ember):  # noqa: F811
    said = []
    ember.message.connect(said.append)
    ember._heroic.refresh()
    assert wait(lambda: ember._heroic.ready == 3)
    ember._heroic.bring(["epic-Quail", "gog-777", "epic-Other"])
    assert wait(lambda: said and not ember._heroic.working)
    assert "2 games brought in" in said[-1] and "No saves were found for Unreal" in said[-1] and "drive" in said[-1]
    assert not ember._downloads.importing
    assert wait(lambda: ember.details("epic-Quail").get("shared"))
    ember._downloads.uninstall("epic-Quail")
    assert "back with Heroic" in said[-1] and (GAMES / "Quail/game.exe").is_file()


# ---------------------------------------------------------------- Problem reports
def test_reports_leave_out_anything_private(ember):  # noqa: F811
    report.note(f"{HOME}/secret me@mail.com 76561190000000000 {'ab12' * 8} token=eyJhbGciOi1{'x' * 40} but not this")
    try:
        raise RuntimeError("broken thing")
    except RuntimeError as error:
        assert "problem report" in main.plain(error)
    ember.copyReport()
    text = main.QGuiApplication.clipboard().text()
    assert "broken thing" in text and "but not this" in text and "Launchers:" in text
    for secret in (str(HOME), "me@mail.com", "7656119", "ab12ab12", "eyJhb"):
        assert secret not in text


def test_reports_stay_small(monkeypatch):
    monkeypatch.setattr(report, "LIMIT", 500)
    for number in range(60):
        report.note(f"line {number}")
    assert report.LOG.stat().st_size <= 500 and "line 59" in report.LOG.read_text()


# ---------------------------------------------------------------- Weekly copies
def test_a_copy_is_kept_each_week():
    storage.write_json(storage.SETTINGS, {})
    for file in backup.COPIES.glob("*"):
        file.unlink()
    backup.weekly()
    backup.weekly()  # too soon for another
    assert len(list(backup.COPIES.glob("*.zip"))) == 1
    old = time.time() - 8 * 86400
    for number in range(5):
        file = backup.COPIES / f"Ember settings {number}.zip"
        file.write_bytes(b"")
        os.utime(file, (old - number, old - number))
    for file in backup.COPIES.glob("Ember settings 20*"):
        file.unlink()
    backup.weekly()
    assert sorted(file.name[15:16] for file in backup.COPIES.glob("*.zip")) == ["0", "1", "2"]
