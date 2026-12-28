"""The parts that feed the screens: launcher sections, collections and Windows game options."""

import json
import os
import time

import pytest
from PySide6.QtCore import QCoreApplication, QUrl
from PySide6.QtGui import QGuiApplication

from ember import app as main
from ember import feeds, net, proton, secrets, storage


def wait(check, seconds=8):
    end = time.monotonic() + seconds
    while time.monotonic() < end and not check():
        QCoreApplication.processEvents()
        time.sleep(0.01)
    return check()


@pytest.fixture
def ember(monkeypatch):
    """A whole Ember with no screen, no internet and no Wallet."""
    QGuiApplication.instance() or QGuiApplication([])

    def offline(*_args, **_options):
        raise OSError("offline")

    monkeypatch.setattr(net, "fetch", offline)
    monkeypatch.setattr(secrets, "load_all", dict)
    monkeypatch.setattr(main.launch, "launchers", lambda: {"Steam": ["steam"], "Lutris": ["lutris"]})
    for file in (storage.COLLECTIONS, storage.WINDOWS_GAMES, storage.SETTINGS, storage.CACHE / "home.json"):
        storage.write_json(file, {})
    program = main.Ember()
    assert wait(lambda: program.ready)
    yield program
    program.close()


def test_favourites_and_collections_are_kept(ember):
    ember.setGroup("steam-620", "Favourites", True)
    ember.setGroup("steam-620", "  Cosy   evenings ", True)
    ember.setGroup("steam-nope", "Favourites", True)
    assert storage.read_json(storage.COLLECTIONS) == {"Favourites": ["steam-620"], "Cosy evenings": ["steam-620"]}
    assert ember.details("steam-620")["groups"] == ["Favourites", "Cosy evenings"]
    ember._library.choose("group", "Cosy evenings")
    assert ember._library.rowCount() == 1
    ember.setGroup("steam-620", "Cosy evenings", False)
    assert ember._library.choices["group"] == "" and ember._library.rowCount() > 1


def test_a_launcher_section_copes_with_no_internet(ember):
    hub = ember._hub
    assert hub._state()["name"] == "Steam"
    assert wait(lambda: hub._state()["problem"] != "")
    ember.showHub("Lutris")  # needs no internet
    assert wait(lambda: len(hub._sections.rows) == 3) and hub._state()["problem"] == ""
    assert hub._games.choices["store"] == "lutris"
    ember.showHub("Evil")
    assert hub._state()["name"] == "Lutris"


def test_sections_arrive_and_are_remembered(ember, monkeypatch):
    calls = []

    def part(_context):
        calls.append(1)
        return [feeds.section("a", "wide", "A", [feeds.card("Game", "steam://store/1")]), feeds.section("b", "wide", "Empty")]

    monkeypatch.setitem(feeds.HUBS["Steam"], "parts", (part,))
    ember.showHub("Lutris")
    wait(lambda: not ember._hub._loading)
    ember.showHub("Steam")
    assert wait(lambda: [row["key"] for row in ember._hub._sections.rows] == ["a"])  # empty parts are left out
    ember.showHub("Lutris")
    ember.showHub("Steam")
    assert len(calls) == 1 and len(ember._hub._sections.rows) == 1  # not fetched again


def test_windows_options_are_checked(ember, tmp_path):
    program = tmp_path / "Keep/Keep.exe"
    program.parent.mkdir()
    program.write_bytes(b"MZ")
    windows = ember._windows
    assert windows.guess(QUrl.fromLocalFile(str(program)))["name"] == "Keep"
    assert "problem" in windows.guess(QUrl.fromLocalFile("/etc/passwd"))
    ember._settings["windows_folder"] = str(tmp_path / "Games")
    windows.add("Keep", str(program))
    (game_id,) = proton.load()
    key = f"windows-{game_id}"
    windows.option(key, "opengl", True)
    windows.option(key, "evil", True)
    windows.set(key, "fps", 9999)
    windows.set(key, "proton", "/evil/proton")
    windows.set(key, "folder", "/")
    record = proton.load()[game_id]
    assert (record["options"], record["fps"], record["proton"]) == (["opengl"], 500, "")
    assert record["folder"].startswith(str(tmp_path))
    (proton.Path(record["folder"]) / "save.dat").write_text("precious")
    windows.freshStart(key)
    assert os.listdir(record["folder"]) == []
    assert [path.read_text() for path in (tmp_path / "Games").glob("Keep (old*/save.dat")] == ["precious"]


def test_settings_stay_in_range(ember):
    ember.setSetting("page_speed", 50)
    ember.setSetting("windows_folder", "/")
    ember.setSetting("proton", "/evil")
    assert ember.setting("page_speed") == 3 and ember.setting("windows_folder") == "" and ember.setting("proton") == ""


def test_the_artwork_picker_shows_pictures_and_uses_one(ember, monkeypatch):
    from PySide6.QtCore import QBuffer
    from PySide6.QtGui import QImage

    from ember import art
    buffer, picture = QBuffer(), QImage(60, 90, QImage.Format.Format_RGB32)
    picture.fill(0xFF5500)
    picture.save(buffer, "PNG")
    data = bytes(buffer.data())

    def site(url, params=None, **_options):
        if "/api/" not in url:
            return data
        if "/games/steam/" in url:
            return b'{"data": {"id": 7, "name": "Portal 2"}}'
        first = params["page"] * 50
        count = 50 if first == 0 else 3
        return json.dumps({"data": [{"id": first + n, "url": f"https://cdn2.steamgriddb.com/{first + n}.png"} for n in range(count)]}).encode()

    monkeypatch.setattr(net, "fetch", site)
    ember._keys = {"steamgriddb_api_key": "x"}
    picker, rows = ember._picker, lambda: ember._picker._results.rows
    picker.open("steam-620", "cover")
    assert wait(lambda: len(rows()) == 50 and all(row["preview"] for row in rows())) and picker.status == ""
    picker.loadMore()
    assert wait(lambda: len(rows()) == 53 and all(row["preview"] for row in rows())) and not picker.more
    assert [row["key"] for row in rows()] == [str(n) for n in range(53)]
    picker.setKind("hero")
    assert wait(lambda: len(rows()) == 50 and all(row["preview"] for row in rows()))
    picker.use("4")
    assert wait(lambda: art.find(ember.game_by_key("steam-620"))["hero"])
    wait(lambda: False, 0.2)
    art.remove_choice("steam-620", "hero")
