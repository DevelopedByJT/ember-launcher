import json
import stat
import threading
import urllib.request
from urllib.parse import parse_qs, urlencode, urlsplit

import pytest
from PySide6.QtCore import QBuffer
from PySide6.QtGui import QImage

from ember import (
    art,
    hltb,
    info,
    launch,
    library,
    net,
    secrets,
    sources,
    steam_account,
    steamgriddb,
    storage,
)
from ember.sources import Game


def picture(kind="PNG", side=8):
    buffer = QBuffer()
    buffer.open(QBuffer.OpenModeFlag.WriteOnly)
    image = QImage(side, side, QImage.Format.Format_RGB32)
    image.fill(0xFF8800)
    image.save(buffer, kind)
    return bytes(buffer.data())


# ------------------------------------------------------------ Finding games
def test_finds_real_games_and_ignores_tampered_ones():
    games, problems = sources.scan()
    assert {game.key: game.name for game in games} == {
        "steam-620": "Portal 2", "epic-Fern": "Alan Wake", "gog-12345": "Unreal",
        "nexus-0a1b": "Forza", "lutris-3": "Battle.net",
    }
    assert problems == []


def test_a_game_folder_cannot_point_outside_steam():
    portal = next(game for game in sources.scan()[0] if game.name == "Portal 2")
    assert portal.folder.endswith("steamapps/common/etc")


def test_lutris_playtime_is_read():
    battlenet = next(game for game in sources.scan()[0] if game.store == "lutris")
    assert (battlenet.minutes, battlenet.last_played) == (150, 1700000000)


@pytest.mark.parametrize("store,game_id", [
    ("steam", "620 --evil"), ("steam", ""), ("steam", "６２０"), ("lutris", "3/../4"),
    ("epic", "a&runner=x"), ("epic", "--flag"), ("epic", "../x"), ("gog", "a b"),
    ("nexus", "0a;ls"), ("nexus", "0a\n"),
])
def test_unsafe_ids_are_refused(store, game_id):
    with pytest.raises(ValueError):
        Game(store, game_id, "Name")


# ------------------------------------------------------------ Launching
def test_launch_commands(monkeypatch):
    monkeypatch.setattr(launch, "flatpak_installed", lambda app: True)
    assert launch.command_for(Game("steam", "620", "x")) == ["steam", "steam://rungameid/620"]
    assert launch.command_for(Game("steam", "620", "x", installed=False), quietly=True) == ["steam", "steam://install/620"]
    assert launch.command_for(Game("lutris", "3", "x"))[-1] == "lutris:rungameid/3"
    assert launch.command_for(Game("gog", "12", "x"))[-1] == "heroic://launch?appName=12&runner=gog"
    assert launch.command_for(Game("nexus", "0a1b", "x"))[-2:] == [str(sources.OLD_NEXUS / "shortcuts/launch-game"), "0a1b"]


def test_programs_start_without_a_shell(tmp_path):
    marker = tmp_path / "it worked; $(true)"
    assert launch.start(["/usr/bin/touch", str(marker)])
    for _ in range(100):
        if marker.exists():
            return
        threading.Event().wait(0.02)
    pytest.fail("program didn't run")


# ------------------------------------------------------------ Internet
@pytest.mark.parametrize("url", [
    "http://store.steampowered.com/", "file:///etc/passwd", "https://example.com/",
    "https://store.steampowered.com.evil.com/", "https://user@store.steampowered.com/",
    "https://evilsteamstatic.com/a.jpg", "https://evilsteamgriddb.com/a.png", "https://store.steampowered.com:8080/",
])
def test_other_sites_are_blocked(url):
    with pytest.raises(net.Blocked):
        net.fetch(url)


def test_redirects_to_another_site_are_blocked():
    request = urllib.request.Request("https://api.igdb.com/v4/games")
    with pytest.raises(net.Blocked):
        net._SameSiteRedirects().redirect_request(request, None, 302, "", {}, "https://store.steampowered.com/")


# ------------------------------------------------------------ Files, keys and pictures
def test_files_are_private_and_damage_is_survivable():
    storage.write_json(storage.SETTINGS, {"a": 1})
    assert stat.S_IMODE(storage.SETTINGS.stat().st_mode) == 0o600
    assert stat.S_IMODE(storage.CONFIG.stat().st_mode) == 0o700
    storage.SETTINGS.write_text("{broken")
    assert storage.read_json(storage.SETTINGS) == {}


def test_keys_are_never_written_to_a_file_when_the_wallet_is_missing(monkeypatch):
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", "unix:path=/nowhere")
    with pytest.raises(secrets.WalletError):
        secrets.save("steam_api_key", "SECRETVALUE")
    for file in storage.HOME.rglob("*"):
        assert not file.is_file() or b"SECRETVALUE" not in file.read_bytes()


@pytest.mark.parametrize("kind", ["PNG", "JPEG", "WEBP"])
def test_real_pictures_are_saved_and_found(kind):
    game = Game("gog", f"art{kind}", "x")
    art.save(picture(kind), game.key, "cover")
    code = art.find(game)["cover"]
    assert not art.ArtProvider._draw(art._paths[code], 60, 90, 6, False).isNull()


@pytest.mark.parametrize("data", [
    b"", b"<svg xmlns='http://www.w3.org/2000/svg'/>", b"<html>", picture()[:40], picture("BMP"),
])
def test_fake_pictures_are_refused(data):
    with pytest.raises(ValueError):
        art.save(data, "gog-1", "cover")


def test_huge_pictures_are_refused():
    with pytest.raises(ValueError):
        art.save(picture(side=8200), "gog-1", "cover")


def test_previews_are_checked_and_shown_from_memory():
    code = art.preview(picture())
    assert not art.ArtProvider._draw(art._previews[code], 20, 20, 0, False).isNull()
    art.forget_previews()
    assert not art._previews
    with pytest.raises(ValueError):
        art.preview(b"<html>not a picture</html>")


def test_going_back_to_the_automatic_picture_only_removes_embers_copy():
    game = Game("gog", "automatic", "x")
    art.save(picture(), game.key, "cover", "downloaded")
    art.save(picture(side=9), game.key, "cover")
    art.remove_choice(game.key, "cover")
    art.remove_choice(game.key, "../../history.json")  # not a picture type: ignored
    assert art.find(game)["cover"]
    assert not (storage.ART / "custom" / game.key / "cover").exists()


# ------------------------------------------------------------ SteamGridDB
def pretend_site(monkeypatch, replies):
    seen = []

    def fake(url, params=None, headers=None, **_):
        net.check(url)
        seen.append((url, params, headers))
        return next((reply for part, reply in replies.items() if part in url), {"data": []})

    monkeypatch.setattr(net, "fetch_json", fake)
    return seen


def test_the_right_game_is_picked_first(monkeypatch):
    names = [{"id": 1, "name": "BioShock 2"}, {"id": 2, "name": "BioShock"}]
    pretend_site(monkeypatch, {"autocomplete": {"data": names}})
    found = steamgriddb.matches(Game("epic", "b", "BioShock Legacy Edition"), "key")
    assert [option["id"] for option in found] == [2, 1]


def test_adult_pictures_are_left_out_and_the_key_stays_out_of_the_address(monkeypatch):
    seen = pretend_site(monkeypatch, {"grids": {"data": [{"id": 5, "url": "u", "thumb": "t"}]}})
    assert steamgriddb.pictures(9, "cover", "SECRET")[0]["key"] == "5"
    url, params, headers = seen[0]
    assert params["nsfw"] == "false" and "SECRET" not in url + str(params)
    assert headers == {"Authorization": "Bearer SECRET"}


def test_website_links(monkeypatch):
    art_list = {"data": [{"id": 5, "width": 600, "height": 900, "url": "tall"},
                         {"id": 6, "width": 920, "height": 430, "url": "wide"}]}
    pretend_site(monkeypatch, {"grids": art_list, "heroes": {"data": [{"id": 7, "url": "back"}]}})
    assert steamgriddb.picture_from_link(1, "sgdb://boop/grid/5", "k") == ("cover", "tall")
    assert steamgriddb.picture_from_link(1, "sgdb://boop/grid/6/nonsteam", "k") == ("wide", "wide")
    assert steamgriddb.picture_from_link(1, "sgdb://boop/hero/7/default", "k") == ("hero", "back")


@pytest.mark.parametrize("link", [
    "sgdb://boop/grid/5;reboot", "sgdb://boop/grid/../../x", "sgdb://boop/icon/5", "sgdb://boop/grid/",
    "sgdb://other/grid/5", "https://evil.com/grid/5", "sgdb://boop/grid/5\n", "",
])
def test_odd_links_are_refused(link):
    with pytest.raises(steamgriddb.SiteError):
        steamgriddb.picture_from_link(1, link, "k")


def test_links_are_ignored_unless_you_opened_the_site_from_ember():
    from PySide6.QtCore import QObject

    from ember.picker import Picker

    class Background:
        def run(self, *_):
            pytest.fail("an unexpected link was acted on")

    class Ember(QObject):
        details = staticmethod(lambda key: {})

    owner = Ember()
    picker, said = Picker(owner, Background()), []
    picker.message.connect(said.append)
    picker.receive("sgdb://boop/grid/5")
    picker._set(key="steam-620", site_game=1)
    picker.receive("sgdb://boop/grid/5")
    assert said == ["Open the website from a game's artwork page in Ember first"] * 2
    picker.receive("sgdb://boop/test")
    assert said[-1] == "The website button is working"


# ------------------------------------------------------------ Steam sign-in
def sign_in_with(change=None, steam_says=b"ns:x\nis_valid:true\n", monkeypatch=None):
    """Pretend to be Steam: answer the sign-in page, optionally tampering with the reply."""
    monkeypatch.setattr(net, "fetch", lambda *a, **k: steam_says)

    def browser(url):
        query = {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}
        account = "https://steamcommunity.com/openid/id/76561198000000001"
        reply = {
            "openid.mode": "id_res", "openid.op_endpoint": steam_account.LOGIN,
            "openid.return_to": query["openid.return_to"], "openid.claimed_id": account,
            "openid.identity": account, "openid.signed": ",".join(steam_account.SIGNED_FIELDS),
            **(change or {}),
        }
        target = query["openid.return_to"] + "?" + urlencode(reply)
        threading.Thread(target=lambda: urllib.request.build_opener(
            urllib.request.ProxyHandler({})).open(target).read(), daemon=True).start()

    return steam_account.sign_in(browser, threading.Event(), wait=5)


def test_steam_sign_in(monkeypatch):
    assert sign_in_with(monkeypatch=monkeypatch) == "76561198000000001"


@pytest.mark.parametrize("change", [
    {"openid.claimed_id": "https://evil.com/openid/id/76561198000000001"},
    {"openid.identity": "https://steamcommunity.com/openid/id/76561198000000002"},
    {"openid.return_to": "http://127.0.0.1:1/other"},
    {"openid.signed": "claimed_id"},
    {"openid.mode": "cancel"},
])
def test_tampered_steam_replies_are_refused(change, monkeypatch):
    with pytest.raises(steam_account.SteamError):
        sign_in_with(change, monkeypatch=monkeypatch)


def test_steam_must_confirm(monkeypatch):
    with pytest.raises(steam_account.SteamError):
        sign_in_with(steam_says=b"is_valid:false\n", monkeypatch=monkeypatch)


def test_steam_key_is_never_in_the_address(monkeypatch):
    seen = {}

    def fake(url, params=None, headers=None, limit=0):
        seen.update(url=url + json.dumps(params), headers=headers)
        return {"response": {"games": [{"appid": 620, "name": "Portal 2"}]}}

    monkeypatch.setattr(net, "fetch_json", fake)
    key = "0123456789abcdef" * 2
    assert steam_account.owned_games("76561198000000001", key)[0]["name"] == "Portal 2"
    assert key not in seen["url"] and seen["headers"] == {"x-webapi-key": key}


# ------------------------------------------------------------ Descriptions
def test_only_the_same_game_is_matched():
    results = [{"name": "Blasphemous 2"}, {"name": "BLASPHEMOUS™"}, {"name": "BioShock"}]
    assert info.pick("Blasphemous", results) == results[1]
    assert info.pick("BioShock Legacy Edition", results) == results[2]
    assert info.pick("Portal", results) is None


def test_steam_and_igdb_are_combined(monkeypatch):
    def fake(url, params=None, body=None, headers=None):
        if "storesearch" in url:
            return {"items": [{"id": 870780, "name": "Alan Wake"}]}
        if "appdetails" in url:
            return {"870780": {"success": True, "data": {
                "short_description": "Rock &amp; roll", "genres": [{"description": "Action"}],
                "release_date": {"date": "14 May, 2010"}}}}
        if "token" in url:
            return {"access_token": "t", "expires_in": 3600}
        if "time_to_beats" in url:
            return [{"hastily": 36000, "normally": 54000}]
        return [{"id": 1, "name": "Alan Wake", "summary": "Other",
                 "cover": {"image_id": "co1"}}]

    monkeypatch.setattr(net, "fetch_json", fake)
    monkeypatch.setattr(hltb, "times", lambda titles, pick: [])  # HowLongToBeat doesn't know it
    keys = {"igdb_client_id": "a", "igdb_client_secret": "b"}
    found = info.lookup(Game("epic", "Fern", "Alan Wake"), keys)
    assert (found["summary"], found["year"]) == ("Rock & roll", "2010")
    assert (found["times"], found["times_from"]) == ([36000, 54000, None], "IGDB")
    assert "870780/library_600x900_2x.jpg" in found["links"]["cover"][0]
    assert info.is_fresh(found, True)


def test_howlongtobeat(monkeypatch):
    """A pretend howlongtobeat.com, answering the way the real one does."""
    seen = []

    def fake(url, params=None, body=None, headers=None, limit=0, timeout=0):
        seen.append(url)
        net.check(url)
        if url.endswith(".js"):
            return b'fetch("/api/find/x",{method:"POST",headers:{}})'
        if "/init" in url:
            return b'{"token":"t","hpKey":"k","hpVal":"v"}'
        if body:
            game = {"game_id": 1, "game_name": "BioShock", "game_alias": "", "game_type": "game",
                    "comp_main": 43200, "comp_plus": 54000, "comp_100": 0, "comp_all": 1, "comp_all_count": 1}
            return json.dumps({"data": [{**game, "game_name": "BioShock 2", "comp_main": 9}, game]}).encode()
        return b'<script src="/_next/static/chunks/a.js"></script>'

    monkeypatch.setattr(net, "fetch", fake)
    assert hltb.times(["BioShock Legacy Edition", "bioshock"], info.pick) == [43200, 54000, None]
    assert hltb.times(["Some Other Game"], info.pick) == []
    assert {urlsplit(url).hostname for url in seen} == {"howlongtobeat.com"}


def test_howlongtobeat_library_cannot_go_elsewhere():
    session = hltb.HTMLRequests._get_session()
    with pytest.raises(net.Blocked):
        session.get("https://example.com/", headers={})


def test_a_broken_howlongtobeat_does_not_lose_other_details(monkeypatch):
    def down(*_):
        raise OSError
    monkeypatch.setattr(hltb, "times", down)
    monkeypatch.setattr(info, "_from_steam", lambda *_: {"summary": "Hello", "links": {}})
    found = info.lookup(Game("steam", "620", "Portal 2"), {})
    assert found["summary"] == "Hello" and found["times"] == []
    assert info.is_fresh(found, False)
    found["at"] -= 2 * info.DAY
    assert not info.is_fresh(found, False)


# ------------------------------------------------------------ Sorting and searching
def test_filters_and_sorting():
    none = dict.fromkeys(art.KINDS, "")
    games = [Game("steam", "1", "Beta", last_played=5), Game("gog", "2", "alpha", size=9),
             Game("steam", "3", "Gamma", installed=False)]
    model = library.GameModel()
    model.show([library.describe(game, {}, {}, none) for game in games])
    view = library.GameFilter(model)

    def names():
        return [view.index(row, 0).data(library.GAME)["name"] for row in range(view.rowCount())]

    assert names() == ["alpha", "Beta", "Gamma"]
    view.choose("sort", "recent")
    assert names()[0] == "Beta"
    view.choose("installed", "no")
    assert names() == ["Gamma"]
    view.choose("installed", "")
    view.choose("search", "ALPH")
    assert names() == ["alpha"]
