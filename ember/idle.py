"""Notices when you've left Ember alone for a while, so the showcase can start."""

import time

from PySide6.QtCore import Property, QEvent, QObject, QTimer, Signal, Slot

from ember import proton

WAIT = 5 * 60
WAKES = {QEvent.Type.MouseMove, QEvent.Type.MouseButtonPress, QEvent.Type.Wheel, QEvent.Type.KeyPress, QEvent.Type.TouchBegin}


class Idle(QObject):
    changed = Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self._window = None
        self._last, self._showing, self._place = time.monotonic(), False, None
        self._check = QTimer(self, interval=20_000)
        self._check.timeout.connect(self._look)

    def watch(self, window):
        self._window = window
        window.installEventFilter(self)
        self._check.start()

    def eventFilter(self, _window, event):
        if event.type() not in WAKES:
            return False
        if event.type() == QEvent.Type.MouseMove:  # some systems repeat the same position
            place = event.position().toTuple()
            if place == self._place:
                return self._showing
            self._place = place
        was_showing = self._showing
        self.wake()
        return was_showing  # the press that ends the showcase does nothing else

    @Slot()
    def wake(self):
        self._last = time.monotonic()
        self._show(False)

    @Slot()
    def start(self):
        self._show(True)

    def _show(self, showing):
        if showing != self._showing:
            self._showing = showing
            self.changed.emit()

    def _look(self):
        if (time.monotonic() - self._last > WAIT and self._window.isActive() and not self._window.property("sheets")
                and not proton.playing_anything()):
            self.start()

    showing = Property(bool, lambda self: self._showing, notify=changed)
