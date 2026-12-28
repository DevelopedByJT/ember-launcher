"""Remembers what went wrong, so a problem can be copied into the chat and fixed.

Your home folder, user name, keys, long codes and email addresses are taken out before
anything is written down. Nothing is ever sent anywhere.
"""

import getpass
import platform
import re
import sys
import threading
import time
import traceback

from PySide6.QtCore import QtMsgType, qInstallMessageHandler, qVersion

from ember import __version__, sources, storage

LOG = storage.LOGS / "ember.log"
LIMIT = 200_000
SECRET = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+|\b7656\d{13}\b|\b[0-9a-fA-F]{24,}\b|\b(?=\w*\d)[\w-]{36,}")


def private(text):
    text = text.replace(str(storage.HOME), "~")
    return SECRET.sub("(hidden)", re.sub(rf"\b{re.escape(getpass.getuser())}\b", "(you)", text))


def note(text):
    """Write down a problem. This must never cause another one."""
    try:
        old = LOG.read_bytes() if LOG.is_file() else b""
        entry = f"{time.strftime('%d %b %H:%M:%S')}  {private(text).strip()}\n".encode("utf-8", "replace")
        storage.write_bytes(LOG, (old + entry)[-LIMIT:])
    except OSError:
        pass


def error(problem, where="Ember"):
    note(f"{where}: " + "".join(traceback.format_exception(problem)))


def listen():
    """Catch anything that would otherwise only show in a terminal."""
    def crashed(kind, problem, trace):
        error(problem.with_traceback(trace))
        sys.__excepthook__(kind, problem, trace)

    def from_screens(kind, _context, text):
        print(text, file=sys.stderr)
        if kind != QtMsgType.QtDebugMsg and "addPaths: list is empty" not in text:  # harmless, from the folder chooser
            note(f"Screens: {text}")

    sys.excepthook = crashed
    threading.excepthook = lambda what: error(what.exc_value)
    qInstallMessageHandler(from_screens)


def write(ember):
    """Everything useful for finding a problem, as text."""
    try:
        system = platform.freedesktop_os_release().get("PRETTY_NAME", "")
    except OSError:
        system = platform.system()
    rows = ember.model.rows
    counts = {store: sum(row["store"] == store for row in rows) for store in sources.STORES}
    problems = LOG.read_text(encoding="utf-8", errors="replace").splitlines()[-120:] if LOG.is_file() else []
    return private("\n".join([
        f"Ember {__version__}", f"{system}, Python {platform.python_version()}, Qt {qVersion()}",
        f"Launchers: {', '.join(ember.hubs)}", f"Games: {', '.join(f'{store} {count}' for store, count in counts.items() if count)}",
        f"Couldn't be read: {'; '.join(ember.problems) or 'nothing'}",
        f"Keys saved: {', '.join(ember.savedKeys) or 'none'}", "", "What Ember wrote down:", *(problems or ["No problems"])]))
