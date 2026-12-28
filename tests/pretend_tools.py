"""Stand-ins for the real store and backup tools, so tests need no account or internet.

They answer in exactly the way the real ones do (checked against legendary 0.20.43,
gogdl 1.4.1 and nile 1.2.0).
"""

from ember import storage, tools

COMMON = '''#!/usr/bin/env python3
import json, os, sys, time, signal
from pathlib import Path
words = sys.argv[1:]
def log(text): print(text, file=sys.stderr, flush=True)
def read(path, empty):
    try: return json.loads(Path(path).read_text())
    except (OSError, ValueError): return empty
def write(path, value):
    Path(path).parent.mkdir(parents=True, exist_ok=True); Path(path).write_text(json.dumps(value))
def download(folder):
    folder.mkdir(parents=True, exist_ok=True)
    steps, wait = int(os.environ.get("PRETEND_STEPS", 4)), float(os.environ.get("PRETEND_WAIT", 0.01))
    for step in range(steps + 1):
        done = 100 * step / steps
        log(f"[DLManager] INFO: = Progress: {done:.02f}{'%' if TOOL == 'epic' else ''} ({step}/{steps}), Running for 00:00:01, ETA: 00:{(steps - step) % 60:02d}:30")
        log("[DLManager] INFO:  - Downloaded: 1.00 MiB, Written: 1.00 MiB")
        log(f"[DLManager] INFO:  + Download\\t- {40 + step:.02f} MiB/s (raw) / 60.00 MiB/s (decompressed)")
        time.sleep(wait)
def launch(folder, exe):
    import shlex, subprocess
    wrapper = shlex.split(words[words.index("--wrapper") + 1])
    subprocess.Popen([*wrapper, str(folder / exe), "-from-store", "-AUTH_PASSWORD=topsecret"], cwd=folder)  # like legendary, don't wait
'''
EPIC = COMMON + '''
TOOL = "epic"
home = Path(os.environ["LEGENDARY_CONFIG_PATH"]); words.remove("-y"); user = home / "user.json"; have = home / "installed.json"
if words[0] == "auth" and "--code" in words:
    if words[-1] == "0" * 32: log("[cli] ERROR: Login failed"); sys.exit(1)
    write(user, {"displayName": "PlayerEpic"})
elif words[0] == "auth": user.unlink(missing_ok=True)
elif words[0] == "status": print(json.dumps({"account": read(user, {}).get("displayName", "<not logged in>")}))
elif words[0] == "list":
    game = lambda i, t, **k: {"app_name": i, "app_title": t, "asset_infos": {"Windows": {}}, "metadata": {"keyImages": [
        {"type": "DieselGameBoxTall", "url": "https://cdn1.epicgames.com/fakepic/%d/480/640.jpg" % len(t)}], **k}}
    print(json.dumps([game("Quail", "Control"), game("Sugar", "Celeste"), game("--evil", "Bad"),
                      game("Origin", "Needs EA", customAttributes={"ThirdPartyManagedApp": {"value": "Origin"}})]))
elif words[0] == "info": print(json.dumps({"game": {}, "manifest": {"disk_size": int(os.environ.get("PRETEND_SIZE", 45_000_000_000)), "download_size": 30_000_000_000}}))
elif words[0] in ("install", "update"):
    app = words[1]; games = read(have, {})
    folder = Path(games[app]["install_path"]) if words[0] == "update" else Path(words[words.index("--base-path") + 1]) / app
    if app == "Sugar": log("[cli] ERROR: Installation cannot proceed, exiting."); sys.exit(1)
    download(folder); (folder / "Game.exe").write_text("MZ")
    write(have, games | {app: {"install_path": str(folder), "title": app, "version": "2" if words[0] == "update" else "1", "install_size": 45_000_000_000}})
elif words[0] == "list-installed":
    print("App name,App title,Installed version,Available version,Update available,Install size,Install path,Platform")
    for app, game in read(have, {}).items(): print(f"{app},{app},{game['version']},2,{game['version'] != '2'},1,/x,Windows")
elif words[0] == "uninstall":
    import shutil
    games = read(have, {}); shutil.rmtree(games.pop(words[1])["install_path"]); write(have, games)
elif words[0] == "launch": launch(Path(read(have, {})[words[1]]["install_path"]), "Game.exe")
'''
GOG = COMMON + '''
TOOL = "gog"
login = Path(words[words.index("--auth-config-path") + 1]); words = words[2:]
if words[0] == "auth" and "--code" in words: write(login, {"access_token": "t"}); print(json.dumps({"access_token": "t"}))
elif words[0] == "auth": print(json.dumps(read(login, None)))
elif words[0] == "info": print(json.dumps({"size": {"*": {"download_size": 1, "disk_size": 2000}, "en-US": {"download_size": 1, "disk_size": 500}},
    "folder_name": os.environ.get("PRETEND_FOLDER", "The Witcher"), "buildId": os.environ.get("PRETEND_BUILD", "b1")}))
elif words[0] in ("download", "update"):
    folder = Path(words[words.index("--path") + 1]); folder = folder / "The Witcher" if words[0] == "download" else folder
    download(folder); (folder / f"goggame-{words[1]}.info").write_text("{}"); (folder / "Game.exe").write_text("MZ")
elif words[0] == "launch": launch(Path(words[1]), "Game.exe")
'''
AMAZON = COMMON + '''
TOOL = "amazon"
home = Path(os.environ["NILE_CONFIG_PATH"]) / "nile"; user = home / "user.json"; have = home / "installed.json"
if words[:2] == ["auth", "--login"]: print(json.dumps({"client_id": "c", "code_verifier": "v", "serial": "s", "url": "https://amazon.com/ap/signin?x=1"}))
elif words[0] == "register": write(user, {"name": "Player"})
elif words[:2] == ["auth", "--status"]: print(json.dumps({"Username": "PlayerAmazon", "LoggedIn": user.exists()}))
elif words[:2] == ["auth", "--logout"]: user.unlink(missing_ok=True)
elif words[:2] == ["library", "list"]: print(json.dumps([{"product": {"id": "amzn1.adg.product.x1", "title": "Tomb Raider", "productDetail": {"iconUrl": "https://m.media-amazon.com/fakepic/9/480/640.jpg", "details": {}}}}]))
elif words[0] == "install" and "--info" in words: print(json.dumps({"download_size": 3000}))
elif words[0] == "install":
    folder = Path(words[words.index("--base-path") + 1]) / "Tomb Raider"; download(folder); (folder / "Game.exe").write_text("MZ")
    write(have, [{"id": words[1], "version": "v1", "path": str(folder), "size": 3000}])
elif words[0] == "list-updates": print("[]")
elif words[0] == "launch": launch(Path(read(have, [])[0]["path"]), "Game.exe")
'''
SAVES = COMMON + '''
place = Path(json.loads(Path(words[words.index("--config") + 1], "config.yaml").read_text())["backup"]["path"])
names = words[words.index("--") + 1:] if "--" in words else []
do = next(word for word in words if word in ("find", "backup", "backups", "restore"))
if do == "find": print(json.dumps({"games": {names[0]: {"score": 0.9}} if names and "Unknown" not in names[0] else {}}))
elif do == "backup":
    for name in names or ["Hades"]:
        (place / name).mkdir(parents=True, exist_ok=True); (place / name / f"backup-{time.time_ns()}.zip").write_text("save")
    print(json.dumps({"overall": {"processedGames": len(names) or 12, "changedGames": {"new": 1, "different": 2}}}))
elif do == "backups": print(json.dumps({"games": {n: {"backups": [{"name": f.name, "when": f"2026-12-{10 + i}T18:30:00.1Z"} for i, f in enumerate(sorted((place / n).glob("*.zip")))]} for n in names if (place / n).is_dir()}}))
elif do == "restore": print(json.dumps({"overall": {"processedGames": 1}}))
'''


def install():
    """Put the stand-ins where Ember expects the real tools."""
    for name, code in (("legendary", EPIC), ("gogdl", GOG), ("nile", AMAZON), ("ludusavi", SAVES)):
        file = storage.DATA / "tools" / f"{name}-{tools.TOOLS[name].version}"
        storage.write_bytes(file, code.encode())
        file.chmod(0o700)
