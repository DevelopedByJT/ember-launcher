"""The ideas in Settings > New to try, and the checks that keep Ember safe."""

import os
import re
import stat
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
import shiboken6
from PySide6.QtCore import Q_ARG, QMetaObject, QObject, Qt, QUrl
from PySide6.QtGui import QImage
from PySide6.QtNetwork import QNetworkReply, QNetworkRequest
from test_screens import ember, wait  # noqa: F401 - a fixture

from ember import achievements, art, backup, emulators, extras, net, sources, storage
from ember import app as main


@pytest.fixture(autouse=True)
def fresh():
    for file in (storage.EXTRAS, storage.DAYS, storage.HISTORY):
        file.unlink(missing_ok=True)


# ---------------------------------------------------------------- Trying ideas out
@pytest.fixture
def two_ideas(monkeypatch):
    monkeypatch.setattr(extras, "IDEAS", {"one": ("Idea one", "What it does"), "two": ("Idea two", "What it does")})


def test_answers_switch_ideas_off_and_are_remembered(two_ideas, ember):  # noqa: F811
    ideas = ember._extras
    ideas.answer("one", "remove")
    ideas.answer("two", "change")
    ideas.wish("two", " Bigger ")
    ideas.answer("two", "evil")
    ideas.answer("evil", "keep")
    again = extras.Extras(ember, ideas.jobs)
    assert not again.wants("one") and again.wants("two")
    assert again._wishes == {"two": "Bigger"} and set(again._answers) == {"one", "two"}
    ideas.copyAnswers()
    copied = main.QGuiApplication.clipboard().text()
    assert "Idea one: remove" in copied and "change - Bigger" in copied


def test_hidden_games_only_show_under_hidden(ember):  # noqa: F811
    before, library = ember._library.rowCount(), ember._library
    ember.setGroup("steam-620", "Hidden", True)
    assert library.rowCount() == before - 1 and library.find("steam-620") == -1 and ember._recent.find("steam-620") == -1
    library.choose("group", "Hidden")
    assert library.rowCount() == 1
    ember.setGroup("steam-620", "Hidden", False)
    assert library.rowCount() == before and library.choices["group"] == ""


def test_picking_never_repeats_until_everything_has_had_a_turn(ember):  # noqa: F811
    installed = {game.key for game in ember.games() if game.installed}
    picked = [ember._extras.pick("", "")["key"] for _ in installed]
    assert set(picked) == installed
    assert ember._extras.pick("", "")["key"] != picked[-1]
    assert ember._extras.pick("", "short") == {}  # no times are known here


def test_play_time_is_counted_by_the_day(ember):  # noqa: F811
    ideas, now = ember._extras, int(time.time())
    ideas._totals, ideas._days = {}, {}
    game = sources.Game("steam", "620", "Portal 2", minutes=600, last_played=now)
    ideas.count([game])  # the first look is only a starting point
    assert ideas._days == {}
    ideas.count([sources.Game("steam", "620", "Portal 2", minutes=645, last_played=now)])
    ideas.count([sources.Game("steam", "620", "Portal 2", minutes=645, last_played=now)])
    facts = ideas._activity()
    assert facts["days"][-1]["minutes"] == 45 and facts["days"][-1]["games"] == "Portal 2" and facts["week"] == "45 min"


def test_one_game_has_its_own_play_stats(ember):  # noqa: F811
    ideas, today = ember._extras, extras._day(time.time())
    ideas._days = {today: {"steam-620": 90, "gog-1": 30}, "2026-01-05": {"steam-620": 200}}
    facts = ideas.played("steam-620")
    tiles = {tile["label"]: tile["value"] for tile in facts["tiles"]}
    assert facts["days"][-1]["minutes"] == 90 and facts["most"] == 90 and facts["game"]["name"] == "Portal 2"
    assert tiles["This week"] == "2 hours" and tiles["Longest day, 5 Jan"] == "3 hours"
    assert ideas.played("evil") == {}


def test_screenshots_are_found_and_shown_whole(ember):  # noqa: F811
    folder = sources.STEAM / "userdata/1/760/remote/620/screenshots"
    folder.mkdir(parents=True, exist_ok=True)

    image = QImage(1600, 900, QImage.Format.Format_RGB32)
    image.fill(0x336699)
    image.save(str(folder / "a.jpg"))
    (folder / "b.jpg").write_text("<svg xmlns='http://www.w3.org/2000/svg' width='9' height='9'/>")
    (folder / "notes.txt").write_text("x")
    found = []
    ember._extras.picturesFound.connect(found.append)
    ember._extras.findPictures()
    assert wait(lambda: found) and len(found[0]) == 2 and found[0][0]["name"] == "Portal 2"
    code = next(code for code, path in ember._extras._shots.items() if path.name == "a.jpg")
    fake = next(code for code, path in ember._extras._shots.items() if path.name == "b.jpg")

    class Size:
        setWidth = setHeight = staticmethod(lambda _value: None)

    whole = art.ArtProvider().requestImage(f"fit/800x800x0/{code}", Size, None)
    assert whole.size().toTuple() == (800, 450)
    assert art.ArtProvider().requestImage(f"fit/800x800x0/{fake}", Size, None).size().toTuple() == (1, 1)  # not a real photo


# ---------------------------------------------------------------- Staying safe
def test_only_website_links_are_accepted_at_the_start():
    assert main.website_link(["sgdb://boop/grid/123"]) == "sgdb://boop/grid/123"
    for words in (["--play", "steam-620"], ["sgdb://x y"], ["file:///etc/passwd"], ["sgdb://" + "a" * 500], ["sgdb://a\nb"], []):
        assert main.website_link(words) == ""


def test_the_app_menu_file_copes_with_an_awkward_folder(ember, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setattr(main, "APP_MENU_FILE", tmp_path / "ember.desktop")
    monkeypatch.setattr(storage, "PACKAGE", tmp_path / 'My $(evil) "50%" `folder`/ember')
    assert ember.write_menu_entry()
    runs = [line for line in (tmp_path / "ember.desktop").read_text().splitlines() if line.startswith("Exec=")]
    assert len(runs) == 1 and r'My \\$(evil) \\"50%%\\" \\`folder\\`' in runs[0]


def test_the_logo_matches_the_colours(ember, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setattr(main, "APP_MENU_FILE", tmp_path / "ember.desktop")
    assert ember.write_menu_entry()
    for theme in main.CHOICES["theme"]:
        ember.setSetting("theme", theme)
        assert (main.ASSETS / f"logo/{theme}.svg").is_file() and (main.ASSETS / f"logo/{theme}-mark.svg").is_file()
        assert f"logo/{theme}.svg" in (tmp_path / "ember.desktop").read_text()
    ember.setSetting("theme", "ember")


def test_the_screens_cannot_go_online_by_themselves():
    hits = []

    class Site(BaseHTTPRequestHandler):
        def do_GET(self):
            hits.append(self.path)
            self.send_error(404)

        log_message = staticmethod(lambda *_: None)

    with HTTPServer(("127.0.0.1", 0), Site) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        manager = main.NoInternet().create(None)
        reply = manager.get(QNetworkRequest(QUrl(f"http://example.com:{server.server_port}/x")))
        assert wait(reply.isFinished) and reply.error() != QNetworkReply.NetworkError.NoError
        server.shutdown()
    assert hits == []


def test_embers_folders_are_private():
    storage.DATA.mkdir(parents=True, exist_ok=True)
    storage.DATA.chmod(0o755)  # how an older version left it
    storage.lock_down()
    for folder in (storage.CONFIG, storage.DATA, storage.CACHE):
        assert stat.S_IMODE(folder.stat().st_mode) == 0o700


def test_a_settings_copy_is_private_and_not_written_through_a_link(tmp_path, monkeypatch):
    storage.write_json(storage.SETTINGS, {})
    monkeypatch.setattr(backup.time, "strftime", lambda _format: "now")
    assert stat.S_IMODE(backup.save(tmp_path).stat().st_mode) == 0o600
    (tmp_path / "Ember settings now.zip").unlink()
    (tmp_path / "precious").write_text("keep")
    (tmp_path / "Ember settings now.zip").symlink_to(tmp_path / "precious")
    with pytest.raises(OSError):
        backup.save(tmp_path)
    assert (tmp_path / "precious").read_text() == "keep"


def test_damaged_files_do_not_stop_ember_opening(monkeypatch):
    main.QGuiApplication.instance() or main.QGuiApplication([])
    monkeypatch.setattr(main.secrets, "load_all", dict)
    monkeypatch.setattr(net, "fetch", lambda *_a, **_k: (_ for _ in ()).throw(OSError("offline")))
    storage.write_json(storage.HISTORY, {"steam-620": "oops", "x": 4})
    storage.write_json(storage.INFO, {"steam-620": ["oops"]})
    storage.write_json(storage.EXTRAS, {"answers": ["pick"], "wishes": None})
    storage.write_json(storage.DAYS, {"totals": {"steam-620": 5}, "days": {"2026-01-01": 5}})
    storage.write_json(achievements.SAVED, {"steam-620": {"list": 5}, "evil": {}, "steam-70": [1]})
    storage.write_json(emulators.FOLDERS, {"ps2": "oops", "evil": {"folder": "/"}, "psp": {"folder": "relative"}, "nes": {}})
    storage.write_json(storage.SETTINGS, {"logo": "spark", "theme": "../../evil"})
    program = main.Ember()
    assert wait(lambda: program.ready) and program.setting("theme") == "ember"
    program.close()
    storage.write_json(storage.SETTINGS, {})
    storage.write_json(storage.INFO, {})


@pytest.fixture
def screens(ember):  # noqa: F811
    """Ember's real window, off screen, and a list of anything it complains about."""
    from PySide6.QtQml import QQmlApplicationEngine
    from PySide6.QtQuickControls2 import QQuickStyle
    QQuickStyle.setStyle("Basic")
    problems, engine = [], QQmlApplicationEngine()
    engine.warnings.connect(lambda found: problems.extend(entry.toString() for entry in found))
    engine.addImageProvider("art", art.ArtProvider())
    engine.rootContext().setContextProperty("ember", ember)
    engine.load(QUrl.fromLocalFile(str(storage.PACKAGE / "qml/Main.qml")))
    window = engine.rootObjects()[0]
    window.requestActivate()
    wait(lambda: False, 0.2)
    yield window, problems
    window.close()
    shiboken6.delete(engine)


def part(window, name):
    return next(item for item in window.findChildren(QObject) if item.metaObject().className().startswith(name + "_"))


@pytest.mark.parametrize("trying", [False, True])
def test_every_screen_opens_without_a_complaint(trying, request):
    if trying:
        request.getfixturevalue("two_ideas")
    ember, (window, problems) = request.getfixturevalue("ember"), request.getfixturevalue("screens")  # noqa: F811
    assert (part(window, "Settings").property("titles").toVariant()[0] == "New to try") == trying
    for page in (0, 1, 6, 5, 4, 3, 2):
        window.setProperty("page", page)
        wait(lambda: False, 0.2)
    QMetaObject.invokeMethod(part(window, "Picking"), "show")
    for idea in extras.IDEAS:  # and with every idea removed
        ember._extras.answer(idea, "remove")
    for page in (0, 1, 2):
        window.setProperty("page", page)
        wait(lambda: False, 0.2)
    ember._idle.start()
    wait(lambda: False, 0.2)
    assert problems == []


def test_typing_with_a_controller(ember, screens):  # noqa: F811
    window, problems = screens
    pad, keyboard = ember._pad, part(window, "Keyboard")

    def press(*buttons):
        for button in buttons:
            pad.move(button) if button in ("up", "down", "left", "right") else pad.action.emit(button)
            wait(lambda: False, 0.02)

    QMetaObject.invokeMethod(part(window, "Collections"), "show", Q_ARG("QVariant", ember.details("steam-620")))
    wait(lambda: False, 0.3)
    for _ in range(8):
        if window.property("typing"):
            break
        press("down")
    box = window.activeFocusItem()
    press("accept")
    assert wait(lambda: keyboard.property("visible"))
    wait(lambda: False, 0.3)
    press("accept", "right", "accept", "menu", "left_tab", "accept", "right_tab", "accept")  # q, w, delete, W, @
    assert box.property("text") == "qW@"
    press("down", "down", "down", *["right"] * 8, "accept")  # stops at Done, the last key
    assert wait(lambda: not keyboard.property("visible"))
    assert "qW@" in storage.read_json(storage.COLLECTIONS)  # Done is the same as Enter
    assert problems == []


def test_a_controller_never_skips_a_row(ember, screens):  # noqa: F811
    window, _problems = screens
    window.setProperty("page", 2)
    wait(lambda: False, 0.3)
    ember._pad.move("down")
    seen = [window.activeFocusItem().property("text")]
    for _ in range(12):
        ember._pad.move("down")
        seen.append(window.activeFocusItem().property("text"))
    sections = ["Library", "Stores", "Game info", "Artwork", "Windows games", "Emulators", "Backups", "Display", "About"]
    assert [name for name in dict.fromkeys(seen) if name in sections] == sections[sections.index(seen[0]):]
    ember._pad.move("right")
    for _ in range(40):  # the bottom of a section is the bottom: it never jumps back to the list
        ember._pad.move("down")
        assert window.activeFocusItem().property("text") not in sections


def test_screen_parts_never_share_a_name_with_qt():
    """PySide mixes up a QML part called "Key" with its own Qt.Key, and crashes on Python 3.14."""
    folder = storage.PACKAGE / "qml"
    names = {file.stem for file in folder.glob("*.qml")}
    names |= {name for file in folder.glob("*.qml") for name in re.findall(r"component (\w+)", file.read_text())}
    assert "KeyCap" in names and not names & set(dir(Qt))


def test_sign_in_codes_never_reach_a_game_log(tmp_path):
    from ember import runner
    read, write_end = os.pipe()
    log = tmp_path / "log"
    with os.fdopen(read, "rb") as source, os.fdopen(write_end, "wb", 0) as game, open(log, "wb") as target:
        worker = threading.Thread(target=runner.copy_log, args=(source, target))
        worker.start()
        for piece in (b"start '-AUTH_PASS", b"WORD=0123secret456' -AUTH_LOGIN=unused -epicusername=\"Some", b"one\" end\nnext line\n"):
            game.write(piece)
            time.sleep(0.05)
        game.close()
        worker.join(5)
    text = log.read_text()
    assert "secret" not in text and "Someone" not in text and "next line" in text and "start" in text
