# Ember

One launcher for every game on your Linux computer. It brings Steam, Epic, GOG, Amazon, Heroic, Lutris, Nexus, your own Windows games and emulators into one place, with a mouse, keyboard or controller.

![Ember's Home page, with a big picture of the chosen game and a row of recently played games](docs/home.jpg)

| Library | Achievements |
|---|---|
| ![One game's details in the Library: its description, how long it takes to beat, and time played](docs/library.jpg) | ![The Achievements page, with every game's progress and one game's list](docs/achievements.jpg) |

## What you need

- Linux on an ordinary 64-bit PC (x86_64), with Python 3.13 or newer. It's made and tested on Kubuntu 26.10. Other systems should work, but haven't been tried.
- KDE Wallet or another password store that works the same way, such as GNOME Keyring. It's only needed if you add API keys.

## Start it

On Ember's GitHub page, open **Releases** and download **Source code (zip)** from the newest one. Unzip it somewhere it can stay. Open a terminal in that folder, as your normal user, and run:

```
bash run.sh
```

The first start takes a minute or two while it sets itself up. After that, open **Settings > About** and press **Add to app menu**, so you never need the terminal again.

Some extras, such as choosing artwork from SteamGridDB, need your own free key. Ember shows you where to get each one. Never share your keys.

## Update it

Ember tells you when there's a newer version. To get it:

1. Close Ember.
2. Download the new **Source code (zip)** and unzip it.
3. Copy everything inside it over your old Ember folder, and choose to replace the files.
4. Open Ember as usual.

Your games, settings and sign-ins are kept somewhere else, so they stay as they are.

## Where things live

| Want to change... | Open this file |
|---|---|
| Colours, sizes, speed of fades | `ember/qml/Theme.qml` |
| The Home page | `ember/qml/Home.qml` |
| The Library page | `ember/qml/Library.qml` |
| The box of details about a game | `ember/qml/InfoPanel.qml` |
| The Settings page | `ember/qml/Settings.qml` |
| How games are found | `ember/sources.py` |
| How games are started | `ember/launch.py` |
| The big row of games on Home | `ember/qml/MainRow.qml` |
| What each launcher's section on Home shows | `ember/feeds.py` |
| How those sections look | `ember/qml/Hub.qml` |
| Scroll speed and feel | `ember/qml/Scroll.qml` (pages), `Wheel.qml` (Library list), `Hold.qml` (middle button) |
| Epic, GOG and Amazon | `ember/stores.py` |
| Bringing games in from Heroic | `ember/heroic.py`, `ember/qml/HeroicImport.qml` |
| Problem reports | `ember/report.py` |
| The download queue | `ember/downloads.py`, `ember/qml/Downloads.qml` |
| Save backups | `ember/saves.py` |
| Backing up Ember's own settings | `ember/backup.py` |
| New ideas being tried out, play time and screenshots | `ember/extras.py` |
| The Activity page | `ember/qml/Activity.qml` |
| The Achievements page | `ember/achievements.py`, `ember/qml/Achievements.qml` |
| Emulators, which console each one plays, and the guide's steps | `ember/emulators.py`, `ember/qml/EmulatorGuide.qml` |
| The logo in each colour | `ember/assets/logo` |
| When the showcase starts | `ember/idle.py`, `ember/qml/Showcase.qml` |
| Controller buttons, and how the highlight moves | `ember/pad.py` |
| The on-screen keyboard | `ember/qml/Keyboard.qml` |
| Looking for a newer Ember or Nexus | `ember/updates.py`, `ember/nexus.py` |
| Helper programs and their fingerprints | `ember/tools.py` |
| Windows games: options, add-ons, fixes | `ember/proton.py` |
| Running a Windows game, its log and playtime | `ember/runner.py` |
| The Windows game windows | `ember/qml/AddGame.qml`, `GameOptions.qml`, `FixGame.qml` |
| Descriptions | `ember/info.py` |
| How long to beat | `ember/hltb.py` |
| Saving and drawing pictures | `ember/art.py` |
| The artwork page | `ember/qml/ArtPicker.qml`, `ember/picker.py`, `ember/steamgriddb.py` |
| Steam sign-in | `ember/steam_account.py` |
| What connects the screens to the rest | `ember/app.py` |

Your settings are in `~/.config/ember-launcher`. Your history, pictures and Windows game logs are in `~/.local/share/ember-launcher`. Windows games go in `~/Games/Ember` unless you change it in Settings.

## How it stays safe

- **Starting games:** commands are built from a checked game number. They're never read from a file, and never go through a shell.
- **Keys:** kept in your system's password store, such as KDE Wallet. If it's locked, Ember won't save them anywhere else.
- **Steam password:** typed only on Steam's website. Ember never sees it.
- **Internet:** HTTPS only, and only to the sites listed at the top of `ember/net.py`.
- **Pictures:** every download is checked to be a real picture before it's saved.
- **Website links:** other sites could send SteamGridDB-style links too. Ember only accepts one within 30 minutes of you opening the site from a game's artwork page, and it can only change that game's pictures.
- **The screens can't go online:** only `ember/net.py` can. Game names and descriptions are always shown as plain text, so nothing hidden in one can run or load anything.
- **Newer version notices:** once a day, Ember reads the public lists of Ember and Nexus versions on GitHub. It never downloads or changes either one by itself. Turn it off with the rest of the online info in Settings > Game info.
- **Private folders:** other people who use this computer can't open Ember's folders.
- **Other launchers:** their files are only read, never changed.
- **Games brought in from Heroic:** Ember uses the same game folder, and its own copy of the saves. It never deletes these games. If you update one in Ember, that changes the shared game folder.
- **Problem reports:** kept on this computer. Your name, home folder, keys and long codes are taken out before anything is written down.
- **Shop pages on Home:** no account or list of your games is sent. Steam is asked for news about games you've played, and for your achievements if you've connected your account. Epic and GOG are asked for theirs once you've signed in. Nexus achievements come through Nexus' own helper on this computer. Links can only open the shops' own pages. Turn it all off in Settings > Game info.
- **Emulators:** Ember only passes a game file from a folder you chose to an emulator it knows. An emulator installed as a Flatpak is allowed to read that game's folder, not change it. Ember doesn't come with games or console files (BIOS).
- **Windows games:** each has its own Windows folder. Only a fixed list of switches and add-ons can be used, and launch options go only to the game.
- **Nothing is deleted:** removing a Windows game from Ember, or giving it a fresh folder, leaves its files on the disk.
- **Helper programs** (umu, legendary, gogdl, nile, Ludusavi): Ember downloads one fixed version of each, only when it's needed, and throws it away if the fingerprint is wrong. umu then downloads Proton itself and checks that too.
- **Stores:** you sign in on the store's own website. Ember only gets a one-time code. The sign-ins are kept in files only you can read, separate from Heroic's.
- **Uninstalling** a store game deletes that game's files, after asking you. Its Windows folder is kept, because saves are often in it.
- **Putting old saves back** always backs up the current ones first.
- **Settings backups** never include API keys or sign-ins.
- **Its own parts:** `requirements.txt` locks the exact version and fingerprint of everything Ember installs.

## What it can't protect you from

- **Store sign-ins** for Epic, GOG and Amazon are kept in files that only you can read, but they aren't encrypted. That's how the tools Ember uses work. A harmful program running as you could read them, so if you think your computer has been infected, change your passwords and sign out everywhere on each store's website.
- **Other people's settings files.** Only put back a settings file you saved yourself. One from someone else could start programs you didn't choose.
- **Sign-in codes.** Signing in to a store, and starting an Epic game, passes a one-time code between programs in a way that another person logged in to this computer at that moment could see. It only works once and is used straight away.
- **Bad games.** A Windows game running through Proton can still reach your files, so only install games you trust.

Found a security problem? See [SECURITY.md](SECURITY.md).

## Check it still works after a change

```
.venv/bin/python -m pip install pytest
.venv/bin/python -m pytest
```

## Licence

Copyright (C) 2026 the Ember project.

Ember is free software. You can use it, share it and change it under the [GNU General Public License, version 3](LICENSE). If you share a changed version, you have to share its code too. It comes with no warranty.

## Credits

Ember isn't made by, or connected to, Valve, Epic Games, GOG, Amazon, Microsoft, Nintendo, SteamGridDB, HowLongToBeat, Heroic, Lutris or Nexus. Their names and logos belong to them, and are only used to show which launcher a game comes from. The games and artwork in the pictures above belong to their makers.

It uses PySide6, keyring, SecretStorage and howlongtobeatpy, and downloads umu, legendary, gogdl, nile and Ludusavi when they're needed. The Inter font is included under the SIL Open Font License (`ember/assets/fonts/OFL.txt`).
