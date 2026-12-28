"""Controllers: buttons, sticks, and only listening while Ember is in front."""

import array
from types import SimpleNamespace

import pytest
from test_screens import ember, wait  # noqa: F401 - "ember" is a fixture

from ember import pad


@pytest.fixture
def pretend(ember, monkeypatch, tmp_path):  # noqa: F811
    """A controller with buttons and sticks in the usual order, and a note of what it did."""
    controller = pad.Pad(folder=tmp_path)
    seen = []
    controller.action.connect(seen.append)
    monkeypatch.setattr(controller, "move", seen.append)
    monkeypatch.setattr(controller, "_listening", lambda: controller.in_front)
    controller.in_front = True
    device = SimpleNamespace(sticks=array.array("B", [0, 1, 2, 3, 4, 5, 0x10, 0x11]),
                             buttons=array.array("H", [0x130, 0x131, 0x133, 0x134, 0x136, 0x137]), held={})
    return controller, device, seen


def test_buttons(pretend):
    controller, device, seen = pretend
    for number in range(6):
        controller._handle(device, pad.BUTTON, number, 1)
        controller._handle(device, pad.BUTTON, number, 0)
    controller._handle(device, pad.BUTTON, 99, 1)  # more buttons than expected
    assert seen == ["accept", "back", "menu", "menu", "left_tab", "right_tab"] and controller.lastUsed


def test_a_stick_moves_once_until_it_repeats_or_changes(pretend):
    controller, device, seen = pretend
    for value in (3000, 20000, 25000, 15000, 14000):  # wobbling, but still held
        controller._handle(device, pad.STICK, 0, value)
    assert seen == ["right"]
    assert wait(lambda: len(seen) >= 3)  # held down, so it repeats
    controller._handle(device, pad.STICK, 0, 0)
    before = len(seen)
    controller._handle(device, pad.STICK, 7, -32767)  # the D-pad
    controller._handle(device, pad.STICK, 7, 0)
    assert seen[before:] == ["up"] and not controller._direction


def test_nothing_happens_behind_a_game(pretend):
    controller, device, seen = pretend
    controller.in_front = False
    controller._handle(device, pad.BUTTON, 0, 1)
    assert seen == []


def test_right_stick_scrolls(pretend):
    controller, device, _seen = pretend
    pushes = []
    controller.look.connect(pushes.append)
    controller._handle(device, pad.STICK, 4, 32767)
    assert wait(lambda: len(pushes) > 2) and pushes[0] == 1.0
    controller._handle(device, pad.STICK, 4, 500)
    assert not controller._gliding.isActive()


def test_things_that_are_not_controllers_are_ignored(ember, tmp_path):  # noqa: F811
    (tmp_path / "js0").write_text("not a controller")
    assert not pad.Pad(folder=tmp_path).connected
