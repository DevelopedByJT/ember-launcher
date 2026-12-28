"""Windows games, run with a stand-in for umu so nothing real is started."""

import hashlib
import io
import os
import stat
import subprocess
import sys
import tarfile
import time
import urllib.request
from dataclasses import replace

import pytest
from conftest import HOME, write

from ember import launch, net, proton, sources, storage, tools
from ember.sources import Game

UMU = """#!/bin/sh
echo "args: $@"
echo "prefix: $WINEPREFIX proton: $PROTONPATH id: $GAMEID"
case "$*" in *forever*) setsid sleep 300 & sleep 300;; esac
echo '0024:err:module:import_dll Library MSVCP140.dll (which is needed by L"C:\\\\game.exe") not found'
exit 5
"""


@pytest.fixture
def games(monkeypatch, tmp_path):
    """A clean list of games, a stand-in umu, and a Windows program to add."""
    storage.write_json(storage.WINDOWS_GAMES, {})
    tools = tmp_path / "bin"
    tools.mkdir()
    (tools / "umu-run").write_text(UMU)
    (tools / "umu-run").chmod(0o755)
    monkeypatch.setenv("PATH", f"{tools}:{os.environ['PATH']}")
    program = tmp_path / "Night Harbour/NightHarbour.exe"
    program.parent.mkdir()
    program.write_bytes(b"MZ")
    return program, tmp_path / "Games"


def helper(*words, wait=True):
    process = subprocess.Popen([sys.executable, "-m", "ember.runner", *words], cwd=storage.PACKAGE.parent)
    if wait:
        process.wait(20)
    return process


def added(*details):
    game_id = proton.add(*details)
    return proton.load()[game_id]


def until(check, seconds=10):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if check():
            return True
        time.sleep(0.05)
    return False


# ------------------------------------------------------------ Adding
def test_add_a_game_and_find_it_in_the_library(games):
    program, folder = games
    game_id = proton.add("Night: Harbour/../..", program, folder)
    record = proton.load()[game_id]
    assert record["exe"] == str(program) and not record["setup"]
    assert os.path.dirname(record["folder"]) == str(folder)  # the odd name can't lead anywhere else
    assert stat.S_IMODE(os.stat(record["folder"]).st_mode) == 0o700
    found = next(game for game in sources.scan()[0] if game.store == "windows")
    assert found.id == game_id and found.installed
    second = added("Night: Harbour/../..", program, folder)
    assert second["folder"] != record["folder"]
    proton.forget(game_id)
    assert game_id not in proton.load() and os.path.isdir(record["folder"])


def test_installers_are_recognised_and_the_game_is_found_after(games, tmp_path):
    program, folder = games
    setup = tmp_path / "setup_moonlit_keep_1.2.exe"
    setup.write_bytes(b"MZ")
    record = added("Moonlit Keep", setup, folder)
    assert record["setup"] and not record["exe"]
    inside = proton.Path(record["folder"]) / "drive_c"
    for path, size in (("GOG Games/Keep/Keep.exe", 900), ("GOG Games/Keep/unins000.exe", 5000), ("GOG Games/Keep/tool.exe", 50),
                       ("windows/system32/cmd.exe", 9000), ("GOG Games/Keep/_CommonRedist/vc.exe", 9999)):
        (inside / path).parent.mkdir(parents=True, exist_ok=True)
        (inside / path).write_bytes(b"0" * size)
    (inside / "home").symlink_to(program.parent)
    assert [os.path.basename(path) for path in proton.programs(record)] == ["Keep.exe", "tool.exe"]


@pytest.mark.parametrize("name,expected", [
    ("Night Harbour/NightHarbour.exe", "Night Harbour"), ("Moonlit Keep/launcher.exe", "Moonlit Keep"),
    ("x/setup_old_castle.exe", "old castle"), ("Deep/Deep-Win64-Shipping.exe", "Deep"),
])
def test_names_are_guessed_from_the_file(tmp_path, name, expected):
    assert proton.guess_name(tmp_path / name) == expected or expected in proton.guess_name(tmp_path / name)


@pytest.mark.parametrize("path", ["game.exe", "/nope/game.exe", "/etc/passwd", "/bin/sh"])
def test_only_real_windows_programs_can_be_added(path):
    with pytest.raises(proton.Trouble):
        proton.program(path)


def test_a_tampered_list_is_cleaned_up(games):
    storage.write_json(storage.WINDOWS_GAMES, {
        "../../evil": {"name": "x"}, "0123456789ab": {"name": "ok", "options": ["opengl", "LD_PRELOAD=/x"], "fps": "9; rm"},
        "0123456789ac": "nonsense"})
    records = proton.load()
    assert list(records) == ["0123456789ab"]
    assert records["0123456789ab"]["options"] == ["opengl"] and records["0123456789ab"]["fps"] == 0


# ------------------------------------------------------------ Commands
def test_commands_are_lists_and_launch_options_stay_with_the_game(games):
    program, folder = games
    game_id = proton.add("Night", program, folder)
    record = proton.load()[game_id] | {"arguments": '-windowed "two words" ; rm -rf ~'}
    command = proton.command(record, "play")
    assert command[1:] == [str(program), "-windowed", "two words", ";", "rm", "-rf", "~"]
    assert proton.command(record, "add", "vcrun2022")[1:] == ["winetricks", "-q", "vcrun2022"]
    for task, extra in (("add", "--force"), ("tool", "cmd.exe /c evil"), ("evil", ""), ("file", "/bin/sh")):
        with pytest.raises(proton.Trouble):
            proton.command(record, task, extra)
    with pytest.raises(proton.Trouble):
        proton.command(record | {"arguments": 'an "open quote'}, "play")
    launched = launch.command_for(Game("windows", game_id, "Night"))
    assert launched == [sys.executable, "-m", "ember.runner", "play", game_id]


def test_environment_uses_only_known_switches(games, monkeypatch):
    program, folder = games
    record = added("Night", program, folder)
    monkeypatch.setenv("LD_PRELOAD", "/evil.so")
    monkeypatch.setenv("WINEPREFIX", "/somewhere/else")
    env = proton.environment(record | {"options": ["opengl"], "fps": 60, "steam_id": "620", "proton": "/not/a/proton"}, "tag")
    assert env["PROTON_USE_WINED3D"] == "1" and env["DXVK_FRAME_RATE"] == "60"
    assert env["GAMEID"] == "umu-620" and env["PROTONPATH"] == "GE-Proton"
    assert env["WINEPREFIX"] == record["folder"] and "LD_PRELOAD" not in env
    assert proton.environment(record | {"steam_id": "1; evil"}, "tag")["GAMEID"] == "umu-default"


def test_proton_versions_are_listed_newest_first():
    for name in ("GE-Proton9-27", "GE-Proton10-9", "GE-Proton10-25"):
        write(f".local/share/Steam/compatibilitytools.d/{name}/proton", "")
        write(f".local/share/Steam/compatibilitytools.d/{name}/toolmanifest.vdf", "")
    write(".local/share/Steam/compatibilitytools.d/broken/readme", "")
    assert list(proton.versions().values()) == ["GE-Proton10-25", "GE-Proton10-9", "GE-Proton9-27"]


# ------------------------------------------------------------ The helper
def test_the_helper_runs_a_game_and_explains_a_failure(games):
    program, folder = games
    game_id = proton.add("Night", program, folder)
    assert helper("play", game_id).returncode == 0
    log = proton.read_log(game_id)
    assert f"args: {program}" in log and "id: umu-default" in log and "proton: GE-Proton" in log
    assert proton.clues(log) == [{"text": "A Windows part is missing: Visual C++.", "fix": "vcrun2022"}]
    result = storage.read_json(storage.DATA / "results" / f"{game_id}.json")
    assert result["failed"] and result["task"] == "play" and not result["stopped"]
    assert not (storage.PLAYED / f"windows-{game_id}.json").exists()  # too short to count as playing
    assert not proton.is_running(game_id)
    assert helper("play", "ffffffffffff").returncode == 3


def test_a_running_game_is_noticed_and_can_be_stopped(games):
    program, folder = games
    game_id = proton.add("Night", program, folder)
    proton.change(game_id, arguments="forever")
    process = helper("play", game_id, wait=False)
    assert until(lambda: "args" in proton.read_log(game_id)) and proton.is_running(game_id)
    assert helper("play", game_id).returncode == 3  # it can't be started twice

    def ours():
        found = 0
        for entry in proton.Path("/proc").glob("[0-9]*"):
            try:
                found += b"sleep" in (entry / "cmdline").read_bytes() and b"EMBER_RUN=" in (entry / "environ").read_bytes()
            except OSError:
                continue
        return found

    assert until(lambda: ours() == 2)
    proton.stop(game_id)
    process.wait(20)
    assert ours() == 0 and not proton.is_running(game_id)  # even the part that ran off on its own
    assert storage.read_json(storage.DATA / "results" / f"{game_id}.json")["stopped"]


def test_playtime_adds_up():
    from ember.runner import add_playtime
    add_playtime("windows-0123456789ab", 600)
    add_playtime("windows-0123456789ab", 330)
    assert storage.read_json(storage.PLAYED / "windows-0123456789ab.json")["minutes"] == 15.5


def test_a_broken_umu_is_not_mistaken_for_success():
    log = "INFO: umu\nTraceback (most recent call last):\n  File\nSyntaxError: vdf\n"
    assert proton.umu_failed(log) and proton.clues(log)[0]["fix"] == "proton"
    assert not proton.umu_failed("INFO: all fine") and proton.clues("INFO: all fine") == []


# ------------------------------------------------------------ Getting umu
def test_umu_is_thrown_away_if_its_fingerprint_is_wrong(monkeypatch):
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w") as archive:
        entry = tarfile.TarInfo("umu/umu-run")
        entry.size = 4
        archive.addfile(entry, io.BytesIO(b"code"))
    monkeypatch.setattr(tools.shutil, "which", lambda name: None)
    monkeypatch.setattr(net, "fetch", lambda *a, **k: data.getvalue())
    with pytest.raises(tools.Trouble):
        tools.get("umu-run")
    assert tools.path("umu-run") is None
    right = replace(tools.TOOLS["umu-run"], sha256=hashlib.sha256(data.getvalue()).hexdigest())
    monkeypatch.setitem(tools.TOOLS, "umu-run", right)
    tools.get("umu-run")
    file = tools.need("umu-run")
    assert open(file, "rb").read() == b"code" and stat.S_IMODE(os.stat(file).st_mode) == 0o700
    os.unlink(file)


def test_only_github_downloads_may_move_to_another_site():
    request = urllib.request.Request("https://github.com/x")
    handler = net._SameSiteRedirects()
    assert handler.redirect_request(request, None, 302, "", {}, "https://release-assets.githubusercontent.com/y")
    for start, end in (("https://github.com/x", "https://www.gog.com/"),
                       ("https://api.igdb.com/x", "https://release-assets.githubusercontent.com/y")):
        with pytest.raises(net.Blocked):
            handler.redirect_request(urllib.request.Request(start), None, 302, "", {}, end)


# ------------------------------------------------------------ Real playtime from other launchers
def test_steam_playtime_is_read_from_this_computer():
    write(".steam/steam/userdata/123/config/localconfig.vdf", '''"UserLocalConfigStore"
{ "Software" { "Valve" { "Steam" { "apps" {
  "620" { "cloud" { "last_sync_state" "synchronized" } "LastPlayed" "1700000500" "Playtime" "125" }
  "70" { "Playtime" "9" } } } } } "friends" { "620" { "Playtime" "99999" } } }''')
    portal = next(game for game in sources.scan()[0] if game.key == "steam-620")
    assert (portal.minutes, portal.last_played) == (125, 1700000500)
    (HOME / ".steam/steam/userdata/123/config/localconfig.vdf").write_text('"broken { { "')
    assert not sources.scan()[1]


def test_heroic_playtime():
    write(".var/app/com.heroicgameslauncher.hgl/config/heroic/store/timestamp.json",
          '{"Fern": {"totalPlayed": 90, "lastPlayed": "2026-12-01T20:00:00.000Z"}, "12345": "odd"}')
    wake = next(game for game in sources.scan()[0] if game.name == "Alan Wake")
    assert (wake.minutes, wake.last_played) == (90, 1796155200)
