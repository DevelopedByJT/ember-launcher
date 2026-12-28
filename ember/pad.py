"""Game controllers. Reads them straight from Linux, and turns buttons into simple actions.

Only listens while Ember's own window is in front, so playing a game never moves things
around in here.
"""

import array
import fcntl
import os
import struct
import time
from pathlib import Path

from PySide6.QtCore import (
    Property,
    QEvent,
    QFileSystemWatcher,
    QObject,
    QPointF,
    QRectF,
    QSocketNotifier,
    Qt,
    QTimer,
    Signal,
    Slot,
)
from PySide6.QtGui import QGuiApplication, QKeyEvent
from PySide6.QtQuick import QQuickItem

FOLDER = Path("/dev/input")
EVENT = struct.Struct("IhBB")  # when, how far, button or stick, which one
BUTTON, STICK, FIRST_LOOK = 1, 2, 0x80
READ_STICKS, READ_BUTTONS = 0x80406A32, 0x84006A34  # Linux's "which button is which" questions
STEAM_COPY = ("28de", "11ff")  # Steam's pretend controller, which repeats a real one
BUTTONS = {0x130: "accept", 0x131: "back", 0x133: "menu", 0x134: "menu", 0x136: "left_tab", 0x137: "right_tab",
           0x13B: "menu", 0x220: "up", 0x221: "down", 0x222: "left", 0x223: "right"}
STICKS = {0x00: ("left", "right"), 0x01: ("up", "down"), 0x10: ("left", "right"), 0x11: ("up", "down")}
LOOK = 0x04  # the right stick, up and down
ARROWS = {"up": Qt.Key.Key_Up, "down": Qt.Key.Key_Down, "left": Qt.Key.Key_Left, "right": Qt.Key.Key_Right}
WAYS = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}
PUSHED, RELEASED = 18000, 12000  # how far a stick must move, out of 32767


class _Device:
    def __init__(self, path):
        self.file = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
        sticks, buttons = array.array("B", bytes(64)), array.array("H", bytes(1024))
        fcntl.ioctl(self.file, READ_STICKS, sticks)
        fcntl.ioctl(self.file, READ_BUTTONS, buttons)
        self.sticks, self.buttons, self.held = sticks, buttons, {}


def _is_steam_copy(path):
    try:
        about = Path("/sys/class/input") / path.name / "device/id"
        return tuple((about / name).read_text().strip() for name in ("vendor", "product")) == STEAM_COPY
    except OSError:
        return False


class Pad(QObject):
    """Sends "accept", "back" and so on to the screens, and moves the highlight itself."""

    action = Signal(str)
    look = Signal(float)  # how far the right stick is pushed, -1 to 1, many times a second
    connectedChanged = Signal()
    usedChanged = Signal()

    def __init__(self, parent=None, folder=FOLDER):
        super().__init__(parent)
        self._folder, self._devices, self._notifiers = folder, {}, {}
        self._menu_open = False
        self._direction, self._looking, self._used = "", 0.0, False
        self._repeat = QTimer(self, singleShot=True)
        self._repeat.timeout.connect(self._again)
        self._gliding = QTimer(self, interval=16)
        self._gliding.timeout.connect(lambda: self.look.emit(self._looking) if self._listening() else None)
        self._settle = QTimer(self, singleShot=True, interval=700)  # a new controller needs a moment
        self._settle.timeout.connect(self._find)
        self._watcher = QFileSystemWatcher([str(folder)] if folder.is_dir() else [], self)
        self._watcher.directoryChanged.connect(lambda: self._settle.start())
        self._find()

    # ------------------------------------------------------------ Finding controllers
    def _find(self):
        paths = sorted(self._folder.glob("js*"))
        real = [path for path in paths if not _is_steam_copy(path)] or paths
        for path in [path for path in self._devices if path not in real]:
            self._forget(path)
        for path in real:
            if path not in self._devices:
                try:
                    device = _Device(path)
                except OSError:
                    continue  # not ready yet, or not a controller
                self._devices[path] = device
                notifier = QSocketNotifier(device.file, QSocketNotifier.Type.Read, self)
                notifier.activated.connect(lambda *_, path=path: self._read(path))
                self._notifiers[path] = notifier
        self.connectedChanged.emit()

    def _forget(self, path):
        self._notifiers.pop(path).setEnabled(False)
        os.close(self._devices.pop(path).file)
        self._point("")
        self._looking = 0.0
        self._gliding.stop()

    def _read(self, path):
        try:
            data = os.read(self._devices[path].file, EVENT.size * 64)
        except BlockingIOError:
            return
        except OSError:
            self._forget(path)
            self.connectedChanged.emit()
            return
        for _when, value, kind, number in EVENT.iter_unpack(data[:len(data) // EVENT.size * EVENT.size]):
            if not kind & FIRST_LOOK:  # the first few only say where everything is resting
                self._handle(self._devices[path], kind, number, value)

    @Slot(bool)
    def showHints(self, used):
        """Switch the hints in the corner between controller buttons and keys."""
        if used != self._used:
            self._used = used
            self.usedChanged.emit()

    # ------------------------------------------------------------ What each part does
    def _handle(self, device, kind, number, value):
        if kind == BUTTON and number < len(device.buttons):
            name = BUTTONS.get(device.buttons[number])
            if name in ARROWS:
                self._hold(device, number, name if value else "")
            elif name and value and self._listening():
                self.showHints(True)
                self.action.emit(name)
        elif kind == STICK and number < len(device.sticks):
            code = device.sticks[number]
            if code in STICKS:
                held = device.held.get(code, "")
                limit = RELEASED if held else PUSHED
                self._hold(device, code, STICKS[code][value > 0] if abs(value) > limit else "")
            elif code == LOOK:
                self._looking = value / 32767 if abs(value) > 6000 else 0.0
                if bool(self._looking) != self._gliding.isActive():
                    self._gliding.start() if self._looking else self._gliding.stop()

    def _hold(self, device, part, direction):
        if device.held.get(part, "") != direction:
            device.held[part] = direction
            self._point(next((held for held in reversed(device.held.values()) if held), ""))

    def _point(self, direction):
        """Start moving one way. It repeats, faster and faster, while you hold on."""
        if direction == self._direction:
            return
        self._direction, self._since = direction, time.monotonic()
        self._repeat.stop()
        if direction:
            self.move(direction)
            self._repeat.start(380)

    def _again(self):
        if self._direction:
            self.move(self._direction)
            self._repeat.start(70 if time.monotonic() - self._since > 1.6 else 120)

    @staticmethod
    def _listening():
        return QGuiApplication.focusWindow() is not None

    # ------------------------------------------------------------ Moving the highlight
    @Slot(str)
    def move(self, direction):
        """Offer an arrow key to whatever is highlighted. If it has no use for it, move on."""
        window = QGuiApplication.focusWindow()
        if window:
            self.showHints(True)
            if not self.press(ARROWS[direction]) and not self._menu_open:  # a menu moves by itself
                self.go(direction)

    @Slot(int, result=bool)
    def press(self, key):
        window = QGuiApplication.focusWindow()
        if not window:
            return False
        for kind in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
            event = QKeyEvent(kind, key, Qt.KeyboardModifier.NoModifier)
            event.ignore()
            QGuiApplication.sendEvent(window, event)
            if kind == QEvent.Type.KeyPress:
                used = event.isAccepted()
        return used

    @Slot(str, result=bool)
    def go(self, direction):
        """Highlight the nearest thing in one direction, inside the same window or page.

        Returns False if there's nothing that way.
        """
        window = QGuiApplication.focusWindow()
        now = window.activeFocusItem() if window and hasattr(window, "activeFocusItem") else None
        if not now:
            return False
        area = now
        while area and not area.property("padArea"):
            area = area.parentItem()
        if not area or area is now:  # a window has just opened, and nothing in it is highlighted yet
            area = area or _area_inside(now) or window.contentItem()
            if stops := [item for item in _stops(area) if item is not now]:
                stops[min(1, len(stops) - 1)].forceActiveFocus(Qt.FocusReason.TabFocusReason)  # 0 is Close
            return bool(stops)
        across, down = WAYS[direction]
        start = _box(now)
        best, shortest = None, float("inf")
        for item in _stops(area):
            box = _box(item)
            if item is now or box.isEmpty():
                continue
            gap = box.center() - start.center()
            ahead = gap.x() * across + gap.y() * down
            # Compare edges sideways, so a wide button counts as "straight down" along its whole width.
            aside = (max(0.0, box.left() - start.right(), start.left() - box.right()) if down
                     else max(0.0, box.top() - start.bottom(), start.top() - box.bottom()))
            if down and aside and item.property("sideways"):
                continue  # a list beside the page, only reached by going sideways
            other_row = 1000 if across and aside else 0  # sideways, stay on the same row if you can
            if other_row and box.left() < start.right() and start.left() < box.right():
                continue  # it's straight above or below, not to the side
            if ahead > 4 and (distance := other_row + ahead + min(aside * 3, 300) + abs(gap.x() * down + gap.y() * across) * 0.15) < shortest:
                best, shortest = item, distance
        if best:
            best.forceActiveFocus(Qt.FocusReason.TabFocusReason)
            _bring_into_view(best)
        return best is not None

    def _set_menu_open(self, is_open):
        self._menu_open = is_open

    menuOpen = Property(bool, lambda self: self._menu_open, _set_menu_open)
    connected = Property(bool, lambda self: bool(self._devices), notify=connectedChanged)
    lastUsed = Property(bool, lambda self: self._used, notify=usedChanged)  # so the key hints can match


def _area_inside(item):
    for child in item.childItems():
        if child.isVisible() and (found := child if child.property("padArea") else _area_inside(child)):
            return found
    return None


def _box(item):
    """Where an item is in the window. (A text box's boundingRect is only the size of its text.)"""
    return item.mapRectToScene(QRectF(0, 0, item.width(), item.height()))


def _stops(item):
    """Everything on screen that can be highlighted."""
    for child in item.childItems():
        if child.isVisible() and child.isEnabled() and child.opacity() > 0:
            if child.activeFocusOnTab():
                yield child
            yield from _stops(child)


def _bring_into_view(item):
    """Scroll whatever holds an item so that all of it shows."""
    area = item.parentItem()
    while area:
        if area.metaObject().className().startswith("QQuickFlickable") and area.property("contentHeight") > area.height():
            content = area.property("contentItem")
            top = item.mapToItem(content, QPointF(0, 0)).y()
            margin, y = 40, area.property("contentY")
            limit = area.property("contentHeight") - area.height()
            wanted = min(y, top - margin) if top - margin < y else max(y, top + item.height() + margin - area.height())
            area.setProperty("contentY", max(0.0, min(limit, wanted)))
            return
        area = area.parentItem() if isinstance(area, QQuickItem) else None
