"""The list of games, in the form the screens can display, sort and filter."""

import time

from PySide6.QtCore import (
    Property,
    QAbstractListModel,
    QByteArray,
    QModelIndex,
    QSortFilterProxyModel,
    Qt,
    Signal,
    Slot,
)

from ember.sources import STORES

GAME = Qt.ItemDataRole.UserRole + 1
HIDDEN = "Hidden"  # an ordinary collection that's left out of every other list


def when(seconds):
    if not seconds:
        return "Not played yet"
    today, day = time.localtime(), time.localtime(seconds)
    days = (time.mktime((*today[:3], 12, 0, 0, 0, 0, -1)) - time.mktime((*day[:3], 12, 0, 0, 0, 0, -1)))
    days = max(0, round(days / 86400))
    if days < 2:
        return ("Played today", "Played yesterday")[days]
    return f"Played {days} days ago" if days < 30 else time.strftime("Last played %-d %b %Y", day)


def size_text(size):
    return f"{size / 1e9:.1f} GB" if size >= 1e8 else f"{size / 1e6:.0f} MB" if size else ""


def hours(seconds):
    return f"{seconds / 3600:.0f} hours" if seconds and seconds >= 5400 else f"{round(seconds / 60)} min" if seconds else ""


RATINGS = {"platinum": "Platinum", "gold": "Gold", "silver": "Silver", "bronze": "Bronze", "borked": "Broken",
           "native": "Made for Linux"}


def rating(info):
    """How well it runs on Linux, such as "Gold, 151 reports"."""
    name, reports = RATINGS.get(info.get("rating"), ""), info.get("reports") or 0
    return f"{name}, {reports:,} report{'s' * (reports != 1)}" if name and reports else name


def describe(game, history, info, art, groups=(), running=False, **extra):
    """Everything a screen shows about one game."""
    own = history.get(game.key, {})
    last = max(game.last_played, own.get("last", 0))
    pace_seconds = info.get("times") or [None] * 3
    paces = zip(("Main story", "Main + extras", "Completionist"), pace_seconds, strict=False)
    return {
        "key": game.key,
        "name": game.name,
        "store": game.store,
        "storeName": game.console or STORES[game.store],
        "installed": game.installed,
        "last": last,
        "played": when(last),
        "minutes": game.minutes,
        "story": next((pace for pace in pace_seconds if pace), 0),  # seconds to finish it, as a rough guide
        "playtime": f"{hours(game.minutes * 60)} played" if game.minutes else "",
        "size": size_text(game.size),
        "bytes": game.size,
        "summary": info.get("summary") or "",
        "genres": ", ".join((info.get("genres") or [])[:3]),
        "year": info.get("year") or "",
        "times": [{"label": label, "value": hours(pace)} for label, pace in paces],
        "developer": info.get("developer") or "",
        "publisher": info.get("publisher") or "",
        "rating": rating(info),
        "steamId": info.get("steam_id") or "",
        "groups": list(groups),
        "running": running,
        "ours": game.ours,
        "shared": game.shared,
        "fromStore": game.ours and game.store != "windows",
        "looked": bool(info),
        "hidden": False,
        "achievements": "",
        **extra,
        **art,
    }


class GameModel(QAbstractListModel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.rows = []

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def data(self, index, role=GAME):
        return self.rows[index.row()] if index.isValid() and role == GAME else None

    def roleNames(self):
        return {GAME: QByteArray(b"game")}

    def show(self, rows):
        """Swap in a new list. If it only gained games or changed details, keep the screen steady."""
        wanted = iter(row["key"] for row in rows)
        if self.rows and all(row["key"] in wanted for row in self.rows):  # the old ones, still in the same order
            for number, row in enumerate(rows):
                if number < len(self.rows) and self.rows[number]["key"] == row["key"]:
                    self.update(number, row)
                else:
                    self.beginInsertRows(QModelIndex(), number, number)
                    self.rows.insert(number, row)
                    self.endInsertRows()
        else:
            self.beginResetModel()
            self.rows = rows
            self.endResetModel()

    def update(self, number, row):
        if self.rows[number] != row:
            self.rows[number] = row
            self.dataChanged.emit(self.index(number), self.index(number))


SORTS = {
    "name": lambda game: (game["name"].casefold(),),
    "recent": lambda game: (-game["last"], game["name"].casefold()),
    "size": lambda game: (-game["bytes"], game["name"].casefold()),
}


class GameFilter(QSortFilterProxyModel):
    """One view of the list: which games to show, and in what order."""

    changed = Signal()

    def __init__(self, model, parent=None, **choices):
        super().__init__(parent)
        self.choices = {"search": "", "store": "", "installed": "", "group": "", "sort": "name", **choices}
        self.setSourceModel(model)
        self.sort(0)
        for signal in (self.modelReset, self.rowsInserted, self.rowsRemoved):
            signal.connect(self.changed)

    def filterAcceptsRow(self, row, parent):
        game, choice = self.sourceModel().rows[row], self.choices
        return (
            choice["search"].casefold() in game["name"].casefold()
            and (not choice["store"] or game["store"] in choice["store"].split())
            and game["hidden"] == (choice["group"] == HIDDEN)
            and (not choice["group"] or choice["group"] in game["groups"])
            and choice["installed"] in ("", "yes" if game["installed"] else "no")
        )

    def lessThan(self, left, right):
        order = SORTS[self.choices["sort"]]
        rows = self.sourceModel().rows
        return order(rows[left.row()]) < order(rows[right.row()])

    @Slot(str, str)
    def choose(self, name, value):
        if name in self.choices and self.choices[name] != value:
            self.beginFilterChange()
            self.choices[name] = value
            self.endFilterChange()
            self.invalidate()
            self.changed.emit()

    @Slot(str, result=int)
    def find(self, key):
        """The position of a game in this view, or -1."""
        for row in range(self.rowCount()):
            if self.index(row, 0).data(GAME)["key"] == key:
                return row
        return -1

    count = Property(int, lambda self: self.rowCount(), notify=changed)
    filters = Property("QVariantMap", lambda self: dict(self.choices), notify=changed)
