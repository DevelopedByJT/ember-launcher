import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Dialogs
import QtQuick.Layouts
import "."

FocusScope {
    id: page
    property bool padArea: true
    property int section: 0
    readonly property var titles: [...(ember.extras.ideas.length ? ["New to try"] : []), "Library", "Stores", "Game info", "Artwork", "Windows games", "Emulators", "Backups", "Display", "About"]
    function show(title) { section = titles.indexOf(title); scroll.contentY = 0 }
    readonly property bool hasIgdb: ember.savedKeys.includes("igdb_client_id") && ember.savedKeys.includes("igdb_client_secret")
    readonly property bool hasArtKey: ember.savedKeys.includes("steamgriddb_api_key")
    readonly property bool hasSteamKey: ember.savedKeys.includes("steam_api_key")
    readonly property bool signingIn: ember.busy.startsWith("Waiting")
    readonly property bool connected: ember.settings.steam_id !== ""
    signal up()
    signal tryOut(string idea)
    Keys.onUpPressed: if (!ember.pad.go("up")) up()
    Keys.onLeftPressed: { ember.pad.go("left"); if (Window.activeFocusItem.sideways) takeFocus() }     // back to the section you're in
    function takeFocus() { names.itemAt(section).forceActiveFocus(Qt.TabFocusReason) }

    Column {
        id: menu
        anchors { left: parent.left; leftMargin: Theme.margin; top: parent.top; topMargin: Theme.px(128) }
        width: Theme.px(250)
        spacing: Theme.px(4)
        Repeater {
            id: names
            model: page.titles
            Btn {
                required property int index
                required property string modelData
                readonly property bool sideways: true       // up and down on the right never jump over here
                width: menu.width
                text: modelData
                quiet: true
                checked: page.section === index
                align: Text.AlignLeft
                onClicked: { page.section = index; scroll.contentY = 0; forceActiveFocus(Qt.MouseFocusReason) }
                Keys.onUpPressed: index ? names.itemAt(index - 1).forceActiveFocus(Qt.TabFocusReason) : page.up()
                Keys.onDownPressed: names.itemAt(index + 1)?.forceActiveFocus(Qt.TabFocusReason)
                Keys.onRightPressed: ember.pad.go("right")
            }
        }
    }

    function count(store) { return ember.stores.find(entry => entry.id === store)?.count ?? 0 }
    function askSteamKey() {
        keyDialog.ask({
            title: "Steam Web API key", website: "https://steamcommunity.com/dev/apikey",
            help: "Steam's page asks for a domain name. You can type localhost. Keep the key private: it's stored in KDE Wallet, not in a file.",
            fields: [{ name: "steam_api_key", label: "Key" }] })
    }

    component Account: SettingRow {     // one store: Refresh, then sign in or out
        id: account
        property alias name: account.title
        property bool signedIn
        property bool busy
        property string action
        property string link        // a page about something new
        signal refresh()
        signal act()
        Btn { visible: account.link !== ""; text: "What's new"; Accessible.name: `What's new in ${account.name}`; onClicked: ember.hub.open(account.link) }
        Btn { visible: account.signedIn; text: "Refresh"; Accessible.name: `Refresh ${account.name}`; enabled: !account.busy; onClicked: account.refresh() }
        Btn { implicitWidth: Theme.px(150); text: account.action; Accessible.name: `${account.name}: ${text}`; enabled: !account.busy; onClicked: account.act() }
    }
    component Section: ColumnLayout {
        required property string title
        visible: page.titles[page.section] === title
        width: parent.width
        spacing: Theme.px(34)
    }

    Flickable {
        id: scroll
        anchors { left: menu.right; leftMargin: Theme.px(56); top: menu.top; bottom: parent.bottom; bottomMargin: Theme.px(56) }
        width: Math.min(Theme.px(900), page.width - x - Theme.margin)
        contentHeight: Array.from(sections.children).find(part => part.visible)?.height ?? 0      // only the open section
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        interactive: false
        ScrollBar.vertical: ScrollBar { policy: scroll.contentHeight > scroll.height + 2 ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff }

        Item {
            id: sections
            width: parent.width - Theme.px(28)      // room for the scroll bar

            Section {
                title: "New to try"
                Txt { text: "Try these, then choose Keep, Change or Remove for each. Remove switches it off straight away, and you can always bring it back."; color: Theme.muted; Layout.fillWidth: true; wrapMode: Text.Wrap; lineHeight: 1.3 }
                Repeater {
                    model: ember.extras.ideas
                    ColumnLayout {
                        id: idea
                        required property var modelData
                        readonly property string answer: ember.extras.answers[modelData.id] ?? ""
                        Layout.fillWidth: true
                        spacing: Theme.px(12)
                        SettingRow {
                            title: idea.modelData.title
                            detail: idea.modelData.detail
                            opacity: idea.answer === "remove" ? 0.55 : 1
                        }
                        RowLayout {
                            spacing: Theme.px(8)
                            Btn { text: "Show me"; enabled: idea.answer !== "remove"; onClicked: page.tryOut(idea.modelData.id) }
                            Item { implicitWidth: Theme.px(12) }
                            Repeater {
                                model: ["Keep", "Change", "Remove"]
                                Btn {
                                    required property string modelData
                                    text: modelData
                                    checked: idea.answer === modelData.toLowerCase()
                                    onClicked: ember.extras.answer(idea.modelData.id, modelData.toLowerCase())
                                }
                            }
                        }
                        Field {
                            visible: idea.answer === "change"
                            Layout.fillWidth: true
                            maximumLength: 500
                            placeholderText: "What should be different?"
                            Accessible.name: placeholderText
                            Component.onCompleted: text = ember.extras.wishes[idea.modelData.id] ?? ""
                            onEditingFinished: ember.extras.wish(idea.modelData.id, text)
                            onVisibleChanged: if (!visible) ember.extras.wish(idea.modelData.id, text)
                        }
                    }
                }
                SettingRow {
                    title: `${Object.keys(ember.extras.answers).length} of ${ember.extras.ideas.length} decided`
                    detail: "Copies every answer, ready to paste."
                    Btn { text: "Copy my answers"; main: true; onClicked: ember.extras.copyAnswers() }
                }
            }
            Section {
                title: "Library"
                SettingRow {
                    title: `${ember.total} games found`
                    detail: ember.stores.filter(store => store.count).map(store => `${store.name}: ${store.count}`).join("     ")
                    Btn { text: "Scan now"; onClicked: { ember.scan(); window.say("Scanning your launchers") } }
                }
                Repeater {
                    model: ember.problems
                    SettingRow { required property string modelData; title: modelData; detail: "Open that launcher once, then scan again." }
                }
                SettingRow {
                    title: "New games"
                    detail: "Ember notices when a launcher installs or removes a game, and updates by itself."
                }
            }
            Section {
                title: "Stores"
                Txt { text: "Sign in once and every game you own shows up in Ember. You sign in on each store's own website, so Ember never sees your password."; color: Theme.muted; Layout.fillWidth: true; wrapMode: Text.Wrap; lineHeight: 1.3 }
                Account {
                    name: "Steam"
                    signedIn: page.connected
                    detail: page.signingIn ? "Waiting for you to sign in, in your web browser" : page.connected ? `Signed in     ${page.count("steam")} games`
                          : page.hasSteamKey ? "Not signed in" : "Not signed in. Steam needs a free key first."
                    busy: ember.busy !== "" && !page.signingIn
                    action: page.signingIn ? "Cancel" : page.connected ? "Sign out" : page.hasSteamKey ? "Sign in" : "Add key"
                    onRefresh: ember.refreshSteam()
                    onAct: page.signingIn ? ember.cancelSignIn() : page.connected ? ember.disconnectSteam() : page.hasSteamKey ? ember.connectSteam() : page.askSteamKey()
                }
                Repeater {
                    model: ember.downloads.accounts
                    Account {
                        required property var modelData
                        name: modelData.name
                        signedIn: !!modelData.account
                        detail: modelData.account ? `Signed in as ${modelData.account}     ${modelData.count} games` : "Not signed in"
                        busy: ember.downloads.busy !== ""
                        action: modelData.account ? "Sign out" : "Sign in"
                        onRefresh: ember.downloads.refresh(modelData.id)
                        onAct: modelData.account ? ember.downloads.signOut(modelData.id) : signIn.ask(modelData)
                    }
                }
                Txt { visible: ember.downloads.busy !== ""; text: ember.downloads.busy; color: Theme.flame; Layout.fillWidth: true; wrapMode: Text.Wrap }
                Repeater {      // these keep their own sign-in, and don't let other apps use it
                    model: ember.launchers.filter(name => ["Heroic", "Lutris", "Nexus"].includes(name))
                    Account {
                        required property string modelData
                        name: modelData
                        signedIn: true
                        detail: (modelData === "Nexus" && ember.nexus.words) || "Keeps its own sign-in. Ember shows the games you've installed."
                        link: modelData === "Nexus" ? ember.nexus.link : ""
                        action: `Open ${modelData}`
                        onRefresh: { ember.scan(); if (modelData === "Nexus") ember.nexus.check(); else window.say(`Looking for ${modelData} games`) }
                        onAct: ember.openLauncher(modelData)
                    }
                }
                Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.cinder }
                SettingRow {
                    visible: ember.heroic.rows.length > 0
                    title: "Bring in your Heroic games"
                    detail: ember.heroic.working || (!ember.heroic.ready ? "None can move just yet. Press Choose games to see why." : `${ember.heroic.ready} of ${ember.heroic.rows.length} can run straight from Ember, saves included. Nothing is downloaded again.`)
                    Btn { text: "Choose games"; onClicked: heroicImport.show() }
                }
                SettingRow {
                    title: "Keep Steam's window out of the way"
                    detail: "Steam has to be running for its games to work. This starts it hidden, so only your game shows."
                    Toggle { setting: "quiet_steam"; Accessible.name: parent.title }
                }
                SettingRow {
                    title: "Pause downloads while I play"
                    detail: "Gives your game the whole internet connection. Works for games started from any launcher."
                    Toggle { setting: "pause_while_playing"; Accessible.name: parent.title }
                }
                SettingRow {
                    visible: page.hasSteamKey
                    title: "Steam key"
                    detail: "Saved in KDE Wallet. Lets Ember ask Steam for your games and achievements."
                    Btn { text: "Replace key"; onClicked: page.askSteamKey() }
                }
                SettingRow {
                    title: "Good to know"
                    detail: "Heroic games start through Heroic until you bring them in. Your sign-ins are kept in files only you can read, and signing out removes them."
                }
            }
            Section {
                title: "Game info"
                SettingRow {
                    title: "Look up descriptions and artwork"
                    detail: "Sends only the names of your games to Steam's store, HowLongToBeat and ProtonDB, and to IGDB if you add its keys. Also checks once a day for a newer Ember or Nexus."
                    Toggle { setting: "online_info"; Accessible.name: parent.title }
                }
                SettingRow {
                    title: "Show shop offers on Home"
                    detail: "Deals, free games and news under each launcher. No account details are sent. Steam is asked for news about games you've played."
                    Toggle { setting: "shop_news"; Accessible.name: parent.title }
                }
                SettingRow {
                    title: "Found so far"
                    detail: ember.progress
                    Btn { text: "Look again"; enabled: ember.settings.online_info; onClicked: ember.lookUpAgain() }
                }
                SettingRow {
                    title: "IGDB keys"
                    detail: page.hasIgdb ? "Saved in KDE Wallet." : "Optional and free. Adds details for games that aren't on Steam."
                    Btn {
                        text: page.hasIgdb ? "Replace keys" : "Add keys"
                        onClicked: keyDialog.ask({
                            title: "IGDB keys", website: "https://api-docs.igdb.com/#getting-started",
                            help: "IGDB uses a free Twitch account. The guide shows how to get both values.",
                            fields: [{ name: "igdb_client_id", label: "Client ID" }, { name: "igdb_client_secret", label: "Client secret" }] })
                    }
                }
            }
            Section {
                title: "Artwork"
                SettingRow {
                    title: "SteamGridDB key"
                    detail: page.hasArtKey ? "Saved in KDE Wallet." : "Free. Lets you pick covers and backgrounds from SteamGridDB."
                    Btn { text: page.hasArtKey ? "Replace key" : "Add key"; onClicked: keyDialog.askSteamGridDB() }
                }
                SettingRow {
                    title: "Website button"
                    detail: ember.settings.one_click ? "Set up. Open the website from a game's artwork page, then press the button on any picture."
                                                     : "Click a picture on steamgriddb.com and it lands in Ember."
                    Btn { text: ember.settings.one_click ? "Set up again" : "Set it up"; onClicked: setUp.open() }
                }
                SettingRow { title: "Change a game's pictures"; detail: "Right-click any game, then choose Change cover or Change background." }
            }
            Section {
                title: "Windows games"
                SettingRow {
                    title: "Usual Proton version"
                    detail: "For every game you haven't given its own. To do that, right-click a game, then Game options."
                    Pick { model: ember.windows.versions; current: ember.settings.proton; onChosen: (path) => ember.setSetting("proton", path) }
                }
                SettingRow {
                    visible: ember.hasProtonTool
                    title: "Get more Proton versions"
                    detail: "Opens ProtonUp-Qt, which you already have. Restart Ember afterwards to see new ones here."
                    Btn { text: "Open ProtonUp-Qt"; onClicked: ember.openProtonTool() }
                }
                SettingRow {
                    title: "Where games go"
                    detail: `${ember.settings.windows_folder || ember.windows.defaultFolder}\nEvery game gets its own folder in here. Installers put big games inside it, so choose a drive with room.`
                    Btn { text: "Change folder"; onClicked: folder.open() }
                }
                SettingRow {
                    title: "Helpers"
                    detail: `MangoHud (frames per second): ${ember.windows.hasOverlay ? "ready" : "not installed"}\nGameMode (more speed): ${ember.windows.hasGameMode ? "ready" : "not installed"}${ember.windows.hasOverlay && ember.windows.hasGameMode ? "" : "\nTo add them, run this in a terminal:  sudo apt install mangohud gamemode"}`
                }
            }
            Section {
                title: "Emulators"
                Txt { text: "Emulators play games from other consoles. Tell Ember where your games are, and they join your Library.\nEmber doesn't come with any games, or with the console files (BIOS) that some emulators ask for."; color: Theme.muted; Layout.fillWidth: true; wrapMode: Text.Wrap; lineHeight: 1.3 }
                SettingRow {
                    title: "New to emulators?"
                    detail: "Pick your console and follow the steps. Ember ticks them off as you go."
                    Btn { main: true; text: "Help me set it up"; onClicked: emulatorGuide.show("") }
                }
                SettingRow {
                    title: "All my games are in one place"
                    detail: "Choose the folder that has one folder for each console inside, with names like snes, ps2 or gamecube."
                    Btn { text: "Choose the folder"; onClicked: romFolder.open() }
                }
                SettingRow {
                    title: "Add one console"
                    detail: "Pick the console, then choose the folder with its games."
                    Pick { id: consolePick; implicitWidth: Theme.px(240); model: ember.emulators.known; onChosen: (path) => current = path; Component.onCompleted: current = model[0].path }
                    Btn { text: "Choose its folder"; onClicked: consoleFolder.open() }
                }
                Repeater {
                    model: ember.emulators.consoles
                    ColumnLayout {
                        id: machine
                        required property var modelData
                        Layout.fillWidth: true
                        spacing: Theme.px(12)
                        SettingRow {
                            title: `${machine.modelData.name}     ${machine.modelData.count} game${machine.modelData.count === 1 ? "" : "s"}`
                            detail: machine.modelData.folder + "\n" + (machine.modelData.players.length ? `Plays with ${machine.modelData.players.find(entry => entry.path === machine.modelData.player)?.name ?? ""}`
                                : machine.modelData.needsCore ? "RetroArch is here, but still needs its part for this console. In RetroArch, open Online Updater, then Core Downloader."
                                : machine.modelData.inStore ? `Needs an emulator. ${machine.modelData.getName} is a good one.` : `Needs an emulator. Press Help to see how to get ${machine.modelData.getName}.`)
                        }
                        RowLayout {
                            spacing: Theme.px(8)
                            Btn { visible: machine.modelData.players.length === 0 && machine.modelData.inStore; main: true; text: machine.modelData.needsCore ? "Open RetroArch" : `Get ${machine.modelData.getName}`; onClicked: ember.hub.open(`${machine.modelData.needsCore ? "open" : "get"}:${machine.modelData.get}`) }
                            Pick { visible: machine.modelData.players.length > 1; implicitWidth: Theme.px(220); model: machine.modelData.players; current: machine.modelData.player; onChosen: (path) => ember.emulators.usePlayer(machine.modelData.id, path) }
                            Btn { text: "Help"; Accessible.name: `Help with ${machine.modelData.name}`; onClicked: emulatorGuide.show(machine.modelData.id) }
                            Btn { text: "Look again"; onClicked: { ember.emulators.refresh(); ember.scan(); window.say(`Looking for ${machine.modelData.name} games`) } }
                            Btn { text: "Take out"; Accessible.name: `Take ${machine.modelData.name} out of Ember`; onClicked: { ember.emulators.remove(machine.modelData.id); window.say("Taken out of Ember. Your files are still there.") } }
                        }
                    }
                }
            }
            Section {
                id: backups
                readonly property var vault: ember.backups.state
                title: "Backups"
                SettingRow {
                    title: "Saved games"
                    detail: backups.vault.ready ? `${backups.vault.busy ? backups.vault.busy + "…" : backups.vault.last ? "Last full backup: " + backups.vault.last : "No full backup yet"}\nUsing: ${backups.vault.used}`
                                                : "Keeps copies of your saves from every launcher. Uses Ludusavi, a free tool that knows where thousands of games keep them."
                    Btn { text: backups.vault.ready ? "Back up everything now" : "Set it up"; enabled: !backups.vault.busy; onClicked: backups.vault.ready ? ember.backups.backUpAll() : ember.backups.setUp() }
                }
                SettingRow {
                    title: "Back up after playing"
                    detail: "For games Ember runs itself: Windows, Epic, GOG and Amazon."
                    Toggle { setting: "backup_after_playing"; enabled: backups.vault.ready; opacity: enabled ? 1 : 0.4; Accessible.name: parent.title }
                }
                SettingRow {
                    title: "Back up everything once a day"
                    detail: "A minute after you open Ember. Covers Steam, Heroic and Lutris games too."
                    Toggle { setting: "backup_daily"; enabled: backups.vault.ready; opacity: enabled ? 1 : 0.4; Accessible.name: parent.title }
                }
                SettingRow {
                    title: "Where save backups go"
                    detail: `${backups.vault.folder}\nA different drive from your games is safest.`
                    Btn { text: "Open"; onClicked: ember.backups.openFolder() }
                    Btn { text: "Change"; onClicked: saveFolder.open() }
                }
                SettingRow { title: "Put old saves back"; detail: "Right-click a game, then Back up or restore saves." }
                SettingRow {
                    title: "Ember's own settings"
                    detail: "Your settings, favourites, collections, play history, Windows game options and chosen artwork, in one file. Keys and sign-ins are left out. Ember also keeps a copy each week by itself. Only put back a file you saved yourself: someone else's could start programs you didn't choose."
                    Btn { text: "Save a copy"; onClicked: copyFolder.open() }
                    Btn { text: "Put back"; onClicked: copyFile.open() }
                }
            }
            Section {
                title: "Display"
                SettingRow {
                    title: "Full screen"
                    detail: "F11 switches this at any time."
                    Toggle { setting: "full_screen"; Accessible.name: parent.title }
                }
                SettingRow {
                    title: `Size of everything: ${Math.round(size.value * 100)}%`
                    detail: "Makes text, buttons and game pictures bigger or smaller."
                    Slide { id: size; setting: "text_size"; from: 0.8; to: 1.4; stepSize: 0.05; Accessible.name: "Size of everything" }
                }
                SettingRow {
                    title: `Page scroll speed: ${Math.round(pace.value * 100)}%`
                    detail: "How far one click of the mouse wheel moves on Home, Downloads, Settings and artwork."
                    Slide { id: pace; setting: "page_speed"; from: 0.3; to: 3; stepSize: 0.1; Accessible.name: "Page scroll speed" }
                }
                SettingRow {
                    title: `Library scroll speed: ${Math.round(turn.value * 100)}%`
                    detail: "How quickly the wheel moves through your games. It doesn't affect the other pages."
                    Slide { id: turn; setting: "library_speed"; from: 0.3; to: 3; stepSize: 0.1; Accessible.name: "Library scroll speed" }
                }
                SettingRow {
                    title: "Colours"
                    detail: "Changes straight away."
                    Row {
                        spacing: Theme.px(10)
                        Repeater {
                            model: ["ember", "ash", "frost", "moss", "violet"]
                            Btn {
                                id: swatch
                                required property string modelData
                                text: modelData.charAt(0).toUpperCase() + modelData.slice(1)
                                checked: ember.settings.theme === modelData
                                onClicked: ember.setSetting("theme", modelData)
                            }
                        }
                    }
                }
                SettingRow {
                    title: "Reduce motion"
                    detail: "Turns off fades and sliding."
                    Toggle { setting: "reduce_motion"; Accessible.name: parent.title }
                }
            }
            Section {
                title: "About"
                SettingRow {
                    title: ember.updates.words ? "There's a newer Ember" : `Ember ${ember.version}`
                    detail: ember.updates.words || "Free software under the GPL-3.0 licence. It comes with no warranty."
                    Btn { visible: ember.updates.link !== ""; text: "Get it"; main: true; onClicked: ember.hub.open(ember.updates.link) }
                    Btn { text: "Check for updates"; onClicked: ember.updates.check() }
                }
                SettingRow {
                    title: "Something not working?"
                    detail: "Copies what went wrong, ready to paste when you ask for help. Your name, keys and sign-ins are left out."
                    Btn { text: "Copy a problem report"; onClicked: ember.copyReport() }
                }
                SettingRow {
                    title: "Open Ember like any other app"
                    detail: "Adds it to your app menu, so you don't need the terminal."
                    Btn { text: "Add to app menu"; onClicked: ember.addToAppMenu() }
                }
                SettingRow {
                    title: ember.pad.connected ? "Controller: connected" : "Controller: none found"
                    detail: "Left stick or D-pad: move around\nA: choose or play\nB: go back\nX or Y: game options\nLB and RB: change page\nRight stick: scroll\nIt only works while Ember is in front, so it never gets in the way of a game."
                }
                SettingRow {
                    title: "Keyboard"
                    detail: "Arrow keys: move around\nEnter: play\nCtrl+F: find a game\nF5: scan for games\nF11: full screen\nEsc: go back\nCtrl+Q: close Ember"
                }
            }
        }
    }
    Scroll { id: wheel; view: scroll }
    function look(push) { wheel.push(push) }
    FolderDialog { id: folder; title: "Choose where Windows games go"; onAccepted: ember.setWindowsFolder(selectedFolder) }
    FolderDialog { id: romFolder; title: "Choose the folder that holds your console folders"; onAccepted: ember.emulators.chooseAll(selectedFolder) }
    FolderDialog { id: consoleFolder; title: "Choose the folder with these games"; onAccepted: ember.emulators.choose(consolePick.current, selectedFolder) }
    FolderDialog { id: saveFolder; title: "Choose where save backups go"; onAccepted: ember.backups.setFolder(selectedFolder) }
    FolderDialog { id: copyFolder; title: "Choose where to keep the copy"; onAccepted: ember.backups.saveSettings(selectedFolder) }
    FileDialog { id: copyFile; title: "Choose an Ember settings file"; currentFolder: ember.backups.copies; nameFilters: ["Ember settings (*.zip)"]; onAccepted: ember.backups.restoreSettings(selectedFile) }
    WebsiteSetUp { id: setUp }
}
