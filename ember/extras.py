"""Ember's extras: choosing a game for you, your play time, screenshots and the showcase.

It also keeps the list of new ideas being tried out. Each can be kept, changed or
removed in Settings > New to try, and a removed one is switched off straight away.
"""

import random
import time
from pathlib import Path

from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices, QGuiApplication

from ember import art, sources, storage
from ember.library import hours

ANSWERS = ("keep", "change", "remove")
IDEAS = {}  # name: (title, what it does and where it is). With none, Settings hides the page
SCREENSHOTS = 400  # the newest ones are plenty
DAY = 86400


def _day(seconds):
    return time.strftime("%Y-%m-%d", time.localtime(seconds))


def _dicts(value):
    """Only the parts of a saved file that look right."""
    return {str(k): v for k, v in value.items() if isinstance(v, dict)} if isinstance(value, dict) else {}


def _numbers(value):
    return {str(k): v for k, v in value.items() if isinstance(v, int | float)} if isinstance(value, dict) else {}


def _texts(value):
    return {str(k): v for k, v in value.items() if isinstance(v, str)} if isinstance(value, dict) else {}


class Extras(QObject):
    changed = Signal()
    activityChanged = Signal()
    picturesFound = Signal("QVariantList")

    def __init__(self, ember, jobs):
        super().__init__(ember)
        self._ember, self.jobs = ember, jobs
        saved = storage.read_json(storage.EXTRAS)
        self._answers = {k: v for k, v in _texts(saved.get("answers")).items() if k in IDEAS and v in ANSWERS}
        self._wishes = _texts(saved.get("wishes"))
        played = storage.read_json(storage.DAYS)
        self._totals = _numbers(played.get("totals"))
        self._days = {day: _numbers(minutes) for day, minutes in _dicts(played.get("days")).items()}
        self._shown, self._shots = [], {}

    # ------------------------------------------------------------ Keep, change or remove
    def wants(self, idea):
        return self._answers.get(idea) != "remove"

    def _save(self):
        storage.write_json(storage.EXTRAS, {"answers": self._answers, "wishes": self._wishes})
        self.changed.emit()

    @Slot(str, str)
    def answer(self, idea, answer):
        """Choosing the same answer again clears it."""
        if idea not in IDEAS or answer not in ANSWERS:
            return
        if self._answers.get(idea) == answer:
            del self._answers[idea]
        else:
            self._answers[idea] = answer
        self._save()

    @Slot(str, str)
    def wish(self, idea, text):
        if idea in IDEAS and text.strip() != self._wishes.get(idea, ""):
            self._wishes[idea] = text.strip()[:500]
            self._save()

    @Slot()
    def copyAnswers(self):
        """Put every answer on the clipboard, ready to paste."""
        lines = []
        for idea, (title, _detail) in IDEAS.items():
            answer = self._answers.get(idea, "not decided")
            wish = self._wishes.get(idea) if answer == "change" else ""
            lines.append(f"{title}: {answer}{f' - {wish}' if wish else ''}")
        QGuiApplication.clipboard().setText("\n".join(lines))
        self._ember.message.emit("Copied. Paste it into the chat with Claude.")

    # ------------------------------------------------------------ Pick something for me
    @Slot(str, str, result="QVariantMap")
    def pick(self, mood, length):
        """An installed game that fits, and hasn't just been suggested."""
        fits = [game for game in self._ember.model.rows if game["installed"] and not game["hidden"]
                and (not mood or bool(game["last"]) == (mood == "carry on"))
                and (not length or 0 < game["story"] and (game["story"] <= 36000) == (length == "short"))]
        fresh = [game for game in fits if game["key"] not in self._shown]
        if not fresh:  # everything has had a turn, so start again
            self._shown = self._shown[-1:] if len(fits) > 1 else []
            fresh = [game for game in fits if game["key"] not in self._shown]
        if not fresh:
            return {}
        chosen = random.choice(fresh)
        self._shown.append(chosen["key"])
        return chosen

    # ------------------------------------------------------------ Play time
    def count(self, games):
        """Work out what's been played since last time, from each launcher's own totals."""
        now, before = {game.key: game.minutes for game in games if game.minutes or game.installed}, self._totals
        if now == before:
            return
        for game in games:
            more = game.minutes - before.get(game.key, game.minutes)
            if more > 0:
                day = self._days.setdefault(_day(game.last_played or time.time()), {})
                day[game.key] = day.get(game.key, 0) + more
        self._totals = before | now
        self._days = dict(sorted(self._days.items())[-400:])
        storage.write_json(storage.DAYS, {"totals": self._totals, "days": self._days})
        self.activityChanged.emit()

    def _rows(self):
        return [row for row in self._ember.model.rows if not row["hidden"]]

    def _fortnight(self, key=""):
        """The last two weeks, for every game or just one."""
        names = {row["key"]: row["name"] for row in self._rows()}
        noon = time.mktime((*time.localtime()[:3], 12, 0, 0, 0, 0, -1))
        days = []
        for ago in range(13, -1, -1):
            when = noon - ago * DAY
            played = self._days.get(_day(when), {})
            if key:
                played = {key: played.get(key, 0)}
            days.append({"minutes": sum(played.values()), "date": time.strftime("%-d", time.localtime(when)),
                         "day": time.strftime("%a", time.localtime(when)) if ago else "Today",
                         "games": "" if key else ", ".join(names[k] for k in sorted(played, key=lambda k: -played[k]) if k in names)})
        return {"days": days, "most": max(day["minutes"] for day in days),
                "week": hours(sum(day["minutes"] for day in days[-7:]) * 60) or "0 min"}

    @Slot(str, result="QVariantMap")
    def played(self, key):
        """One game's own play stats."""
        game = self._ember.details(key)
        if not game:
            return {}
        days = {day: minutes[key] for day, minutes in self._days.items() if minutes.get(key)}
        longest = max(days, key=days.get, default="")
        when = time.strftime(", %-d %b", time.strptime(longest, "%Y-%m-%d")) if longest else ""
        share = 100 * game["minutes"] / max(1, sum(row["minutes"] for row in self._rows()))
        facts = self._fortnight(key)
        return {**facts, "game": game, "tiles": [
            {"label": "Time played", "value": hours(game["minutes"] * 60)},
            {"label": "This week", "value": facts["week"]},
            {"label": f"Longest day{when}", "value": hours(days.get(longest, 0) * 60)},
            {"label": "Of all your play time", "value": f"{share:.0f}%" if share >= 1 else "Under 1%"},
            {"label": "Main story takes", "value": hours(game["story"])},
            {"label": "Achievements", "value": game["achievements"]},
        ]}

    def _activity(self):
        rows = self._rows()
        top = sorted((row for row in rows if row["minutes"]), key=lambda row: -row["minutes"])[:8]
        waiting = [row for row in rows if not row["last"] and not row["minutes"]]
        return {
            **self._fortnight(),
            "total": hours(sum(row["minutes"] for row in rows) * 60) or "0 min",
            "waiting": len(waiting),
            "waitingHours": hours(sum(row["story"] for row in waiting)),
            "top": [{"key": row["key"], "name": row["name"], "text": hours(row["minutes"] * 60),
                     "share": row["minutes"] / top[0]["minutes"], "cover": row["cover"]} for row in top],
        }

    # ------------------------------------------------------------ Screenshots
    @Slot()
    def findPictures(self):
        names = {game.id: game.name for game in self._ember.games() if game.store == "steam"}

        def job():
            files = [(path.stat().st_mtime, path) for path in (sources.STEAM / "userdata").glob("*/760/remote/*/screenshots/*")
                     if path.suffix.lower() in (".jpg", ".png") and path.is_file()]
            return [(art.show(path), path, when) for when, path in sorted(files, reverse=True)[:SCREENSHOTS]]

        def done(found, _error):
            self._shots = {code: path for code, path, _when in found or []}
            self.picturesFound.emit([{
                "code": code, "name": names.get(path.parent.parent.name, "Steam"),
                "when": time.strftime("%-d %B %Y", time.localtime(when))} for code, path, when in found or []])

        self.jobs.run(job, done)

    @Slot(str)
    def openPictureFolder(self, code):
        if code in self._shots:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(self._shots[code]).parent)))

    # ------------------------------------------------------------ Showcase
    @Slot(result="QVariantList")
    def scenes(self):
        found = [{"name": row["name"], "hero": row["hero"]} for row in self._ember.model.rows if row["hero"] and not row["hidden"]]
        random.shuffle(found)
        return found[:40]

    on = Property("QVariantMap", lambda self: {idea: self.wants(idea) for idea in IDEAS}, notify=changed)
    ideas = Property("QVariantList", lambda self: [
        {"id": idea, "title": title, "detail": detail} for idea, (title, detail) in IDEAS.items()], constant=True)
    answers = Property("QVariantMap", lambda self: dict(self._answers), notify=changed)
    wishes = Property("QVariantMap", lambda self: dict(self._wishes), notify=changed)
    activity = Property("QVariantMap", _activity, notify=activityChanged)
