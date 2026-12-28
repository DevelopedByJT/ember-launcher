"""Nexus: the older and newer kinds side by side, and noticing when there's a newer one."""

import json
import shutil

import pytest
from conftest import HOME, write
from test_screens import ember, wait  # noqa: F401 - "ember" is a fixture

from ember import achievements, launch, net, nexus, sources, storage
from ember.sources import Game

NEWER, OLDER = sources.NEXUS[0], sources.OLD_NEXUS


MENU = HOME / ".local/share/applications"


def menu(name, command):
    write(f".local/share/applications/{name}.desktop", f"[Desktop Entry]\nName=Nexus Launcher\nExec={command}\n")


@pytest.fixture
def both(tmp_path):
    """A computer with both kinds of Nexus, and Forza in each."""
    menu("nexus-launcher", "/apps/Nexus-Launcher-0.5.1-x86_64.AppImage")
    menu("org.xodusgaming.nexus", '"/apps/Nexus-x86_64.AppImage"')
    folder = tmp_path / "Forza"
    folder.mkdir()
    (folder / "MicrosoftGame.config").write_text('<Game><TitleId>0x7B1A2C3D</TitleId></Game>')
    storage.write_json(NEWER / "launcher-state.json",
                       {"games": [{"id": "9F-new-1", "title": "FORZA", "installState": "ready", "path": str(folder)}]})
    yield
    shutil.rmtree(NEWER.parent)
    shutil.rmtree(MENU)


def test_a_game_in_both_is_shown_once_and_starts_from_the_newer(both):
    assert [game["id"] for game in sources.nexus()] == ["9F-new-1"]
    game = Game("nexus", "9F-new-1", "Forza")
    assert launch.command_for(game) == ["/apps/Nexus-x86_64.AppImage", "--launch-game", "9F-new-1"]
    write(".local/share/nexus/profile/shortcuts/launch-game", "#!/bin/sh")  # it makes this when you add a shortcut
    assert launch.command_for(game) == ["/bin/sh", str(NEWER / "shortcuts/launch-game"), "9F-new-1"]
    assert launch.nexus_app() == ["/apps/Nexus-x86_64.AppImage"]


def test_once_the_newer_nexus_is_here_the_older_one_never_starts(both):
    saved = NEWER / "launcher-state.json"
    storage.write_json(saved, {"settings": {}})  # nothing brought over yet
    assert [game["id"] for game in sources.nexus()] == ["0a1b"]
    with pytest.raises(ValueError, match="Import saved data"):
        launch.command_for(Game("nexus", "0a1b", "Forza"))
    # Brought over, it keeps its ID. Nexus may give it a slightly different name.
    storage.write_json(saved, {"games": [{"id": "0a1b", "title": "Forza Standard Edition", "installState": "ready"}]})
    assert [(game["id"], game["name"]) for game in sources.nexus()] == [("0a1b", "Forza Standard Edition")]
    assert launch.command_for(Game("nexus", "0a1b", "Forza")) == ["/apps/Nexus-x86_64.AppImage", "--launch-game", "0a1b"]


def test_only_installed_games_are_listed():
    assert list(sources.nexus()) == [{"store": "nexus", "id": "0a1b", "name": "Forza"}]


def test_the_older_nexus_is_never_asked_to_start_the_newer_ones_games(both):
    (MENU / "org.xodusgaming.nexus.desktop").unlink()
    assert launch.nexus_app() == ["/apps/Nexus-Launcher-0.5.1-x86_64.AppImage"]
    with pytest.raises(ValueError):
        launch.command_for(Game("nexus", "9F-new-1", "Forza"))


def test_the_newer_helper_is_shown_where_its_sign_in_is(both):
    helper = NEWER / "nexus-backends/v2/xodus-cli"
    helper.parent.mkdir(parents=True)
    helper.write_text(f"""#!/usr/bin/env python3
import json, os, sys
assert sys.argv[1:] == ["--credential-store", "portable", "--profile", {achievements.NEXUS_LABEL!r}, "achievements", str(0x7B1A2C3D), "--json"]
assert os.environ["NEXUS_CREDENTIAL_STORE"] == "portable" and os.environ["HOME"] == {str(NEWER / "portable-sdk/sdk/home")!r}
print(json.dumps({{"schema": 1, "items": [{{"id": "1", "name": "Winner", "state": "unlocked", "gamerscore": 5}}]}}))""")
    helper.chmod(0o755)
    storage.write_json(NEWER / "nexus-backends/current.json", {"active": "v2"})
    game = Game("nexus", "9F-new-1", "Forza")
    assert [entry["name"] for entry in achievements.nexus(game, None)] == ["Winner"]
    storage.write_json(NEWER / "nexus-backends/current.json", {"active": "../../../../../../bin"})
    with pytest.raises(achievements.NotReady):
        achievements.nexus(game, None)


def releases(*tags):
    return lambda *_args, **_options: json.dumps([{"tag_name": tag} if isinstance(tag, str) else tag for tag in tags]).encode()


def test_the_newest_finished_version_wins(monkeypatch):
    monkeypatch.setattr(net, "fetch", releases("native-v0.6.4", "native-v0.6.10", "v9.0.0", "native-v1.0.0; rm", "native-v../../x",
                                               {"tag_name": "native-v0.7.0", "prerelease": True}, {"tag_name": None}))
    assert nexus.newest() == "0.6.10"


def test_the_notice(ember, monkeypatch):  # noqa: F811
    said, notice = [], ember._nexus
    ember.message.connect(said.append)
    monkeypatch.setattr(net, "fetch", releases("native-v0.6.4"))
    menu("nexus-launcher", "/apps/Nexus-Launcher-0.5.1-x86_64.AppImage %U")
    notice.check()
    assert wait(lambda: said) and "0.6.4 is out, and you have 0.5.1" in said[0]
    assert "separate download" in notice.words and notice.link == nexus.PAGE + "0.6.4"
    launch.page(notice.link)
    said.clear()
    notice._check(quietly=True)  # the daily look only says it once
    wait(lambda: False, 0.3)
    assert said == []
    monkeypatch.setattr(nexus, "yours", lambda: "0.6.4")  # you've updated
    notice.check()
    assert wait(lambda: said) and said == ["Nexus is up to date"] and notice.words == "" and notice.pages() == []
    shutil.rmtree(MENU)
    monkeypatch.undo()
    assert nexus.yours() == "0.5"  # the older kind, with nothing to say which


def test_it_reads_which_version_you_have(both, monkeypatch, tmp_path):
    receipt = tmp_path / "receipt"
    monkeypatch.setattr(nexus, "RECEIPTS", (receipt,))
    assert nexus.yours() == ""  # the newer kind, but which one isn't written down
    receipt.write_text("url=.../native-v0.6.2/Nexus.AppImage")
    assert nexus.yours() == "0.6.2"
