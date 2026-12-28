"""Runs one Windows or emulator game, and keeps going even if Ember is closed.

Ember starts this as its own small program. It writes the game's log, measures how
long you really played, and ends the game properly if you ask Ember to stop it.

    python -m ember.runner play|setup|file|tool|add <game id> [extra]
    python -m ember.runner emulate <game id>
"""

import os
import re
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path
from secrets import token_hex

from ember import emulators, proton, storage, tools

LOG_LIMIT = 5_000_000  # some games write errors forever


SIGN_IN = re.compile(rb"(-(?:AUTH_(?:PASSWORD|LOGIN)|epicuserid|epicusername)=)(?:\"[^\"]*\"|[^\s'\"]+)", re.IGNORECASE)


def copy_log(source, target):
    """Keep a game's log, without the store's sign-in codes. Whole lines, so a code can't slip through in two halves."""
    written = 0
    for line in iter(lambda: source.readline(65536), b""):
        if written < LOG_LIMIT:
            line = SIGN_IN.sub(rb"\1(hidden)", line)
            target.write(line)
            target.flush()
            written += len(line)


def add_playtime(key, seconds):
    path = storage.PLAYED / f"{key}.json"
    before = storage.read_json(path)
    minutes = before.get("minutes", 0) + round(seconds / 60, 1)
    storage.write_json(path, {"minutes": round(minutes, 1), "last": int(time.time())})


def emulate(game_id):
    """Run an emulator with one game, and measure how long you played."""
    started = time.time()
    storage.LOGS.mkdir(parents=True, exist_ok=True, mode=0o700)
    with open(proton.log_path(f"emulated-{game_id}"), "wb") as log:
        game = subprocess.Popen(emulators.command(game_id), env=tools.clean_environment() | {"EMBER_EMULATOR": "1"},
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        copy_log(game.stdout, log)
        code = game.wait()
    if time.time() - started > 20:
        add_playtime(f"emulated-{game_id}", time.time() - started)
    return code


def main(task, game_id, extra=""):
    if task == "emulate":
        return emulate(game_id)
    record = proton.load().get(game_id)
    held = record and proton.lock(game_id, patience=1)  # Ember may be checking it
    if not held:
        return 3  # unknown, or already running
    held.truncate(0)
    held.write(str(os.getpid()))
    held.flush()

    tag, started = token_hex(8), time.time()
    stopped = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stopped.set())
    storage.LOGS.mkdir(parents=True, exist_ok=True, mode=0o700)
    code = 1
    with open(proton.log_path(game_id), "wb") as log:
        try:
            command = proton.command(record, task, extra)
            env = proton.environment(record, tag, storage.read_json(storage.SETTINGS).get("proton", ""))
            log.write(f"{time.strftime('%d %b %Y, %H:%M')}  {record['name']}  ({task} {extra})\n"
                      f"Proton: {env['PROTONPATH']}\n\n".encode())
            log.flush()
            working = record["folder"] if task != "play" else record["path"] or Path(record["exe"]).parent
            game = subprocess.Popen(command, env=env, cwd=working, stdin=subprocess.DEVNULL,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
            reader = threading.Thread(target=copy_log, args=(game.stdout, log), daemon=True)
            reader.start()
            while (game.poll() is None or proton.still_playing(tag)) and not stopped.wait(0.5):
                pass
            if stopped.is_set():
                proton.end_everything(tag)
            code = game.wait(30)
            reader.join(3)
        except (OSError, ValueError, subprocess.TimeoutExpired) as error:
            log.write(f"\n{error}\n".encode())
    seconds = time.time() - started
    if task == "play" and seconds > 20:
        add_playtime(f"windows-{game_id}", seconds)
    storage.write_json(storage.DATA / "results" / f"{game_id}.json", {
        "task": task, "failed": code != 0 or proton.umu_failed(proton.read_log(game_id)),
        "seconds": int(seconds), "at": time.time(), "stopped": stopped.is_set()})
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:4]))
