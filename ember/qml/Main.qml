import QtQuick
import QtQuick.Controls.Basic
import "."

ApplicationWindow {
    id: window
    property int page: 0
    property int sheets: 0       // how many windows are open on top of the page
    property int cameFrom: 0     // where to return after choosing artwork
    readonly property var current: [home, library, settings, artwork, downloads, activity, achievements][page]
    readonly property bool full: ember.settings.full_screen

    title: "Ember"
    color: Theme.coal
    width: 1600
    height: 900
    minimumWidth: 1000
    minimumHeight: 620
    visibility: full ? Window.FullScreen : Window.Maximized
    visible: true

    Binding { target: Theme; property: "scale"; value: Math.max(0.6, Math.min(window.width / 1920, window.height / 1080)) * ember.settings.text_size }
    Binding { target: Theme; property: "still"; value: ember.settings.reduce_motion }
    Binding { target: Theme; property: "name"; value: ember.settings.theme }

    // The page you can see always has the keyboard, unless you're typing a search.
    onPageChanged: if (!bar.search.activeFocus) focusPage()
    function focusPage() { Qt.callLater(() => { if (!keyboard.visible) current.takeFocus() }) }
    function go(number) { page = number; focusPage() }
    function say(text) { toast.text = text; toastTimer.restart() }
    function details(key) {
        for (const name of ["store", "installed", "group"]) ember.library.choose(name, "")
        bar.search.clear()
        go(1)
        Qt.callLater(library.show, key)
    }
    function openArtwork(key, kind) {
        if (page !== 3) cameFrom = page
        ember.picker.open(key, kind)
        go(3)
    }
    function openSettings(title) { settings.show(title); go(2) }
    function openAchievements(key) { if (key) achievements.show(key); go(6) }
    function tryOut(idea) { }     // the Show me buttons in Settings > New to try: say here where each new idea is
    function back() {
        if (page === 5 && activity.goBack()) return
        if (bar.search.text) bar.search.clear()
        else if (page && !bar.search.activeFocus) page = page === 3 ? cameFrom : 0
        focusPage()
    }
    Component.onCompleted: home.takeFocus()

    Home { id: home; anchors.fill: parent; visible: window.page === 0; onMenu: (game) => menu.show(game); onDetails: (key) => window.details(key); onAddGame: adding.start(); onPickOne: picking.show(); onSetUpEmulators: window.openSettings("Emulators"); onUp: bar.takeFocus() }
    Library { id: library; anchors.fill: parent; visible: window.page === 1; onAddGame: adding.start(); onSetUpEmulators: window.openSettings("Emulators"); onOptions: (key) => options.show(key); onMenu: (game) => menu.show(game); onUp: bar.takeFocus() }
    Settings { id: settings; anchors.fill: parent; visible: window.page === 2; onUp: bar.takeFocus(); onTryOut: (idea) => window.tryOut(idea) }
    Activity { id: activity; anchors.fill: parent; visible: window.page === 5; onUp: bar.takeFocus(); onDetails: (key) => window.details(key) }
    Achievements { id: achievements; anchors.fill: parent; visible: window.page === 6; onUp: bar.takeFocus(); onSetUp: window.openSettings("Stores") }

    ArtPicker { id: artwork; anchors.fill: parent; visible: window.page === 3; onClose: window.go(window.cameFrom); onUp: bar.takeFocus() }

    Downloads { id: downloads; anchors.fill: parent; visible: window.page === 4; onUp: bar.takeFocus(); onStores: window.openSettings("Stores"); onDetails: (key) => window.details(key); onRemove: (key) => installing.askRemove(key) }

    Rectangle {     // hides the page as it slides under the top bar
        width: parent.width
        height: Theme.px(130)
        opacity: window.page === 0 && !home.atTop ? 1 : 0
        visible: opacity > 0
        Behavior on opacity { NumberAnimation { duration: Theme.speed } }
        gradient: Gradient {
            GradientStop { position: 0.6; color: Theme.coal }
            GradientStop { position: 1; color: Qt.alpha(Theme.coal, 0) }
        }
    }
    TopBar {
        id: bar
        anchors { top: parent.top; left: parent.left; right: parent.right; margins: Theme.px(22); leftMargin: Theme.px(30); rightMargin: Theme.px(30) }
        page: window.page
        fullScreen: window.full
        onGo: (number) => window.go(number)
        onLeave: window.current.takeFocus()
        onMinimise: window.showMinimized()
        onQuit: window.close()
        search.onTextChanged: { ember.library.choose("search", search.text); if (search.text) window.page = 1 }
        search.onAccepted: library.takeFocus()
    }

    Row {       // key hints
        anchors { right: parent.right; rightMargin: Theme.margin; bottom: parent.bottom; bottomMargin: Theme.px(16) }
        spacing: Theme.px(10)
        visible: window.page === 1 || (window.page === 0 && home.atTop && window.width > window.height * 1.7)    // narrow windows have no room
        Repeater {
            model: ember.pad.lastUsed ? [["A", "Play"], ["X", "Options"], ["B", "Back"], ["LB RB", "Pages"]]
                                      : [...(window.page === 0 ? [["Scroll", "Launchers"]] : []), ["Enter", "Play"], ["Right-click", "Options"], ["Ctrl+F", "Find"]]
            Row {
                required property var modelData
                spacing: Theme.px(7)
                rightPadding: Theme.px(8)
                Rectangle {
                    width: keyName.width + Theme.px(14); height: Theme.px(24); radius: Theme.px(5)
                    color: Theme.cinder
                    Txt { id: keyName; anchors.centerIn: parent; text: parent.parent.modelData[0]; size: 14; font.weight: Font.DemiBold }
                }
                Txt { text: parent.modelData[1]; size: 15; color: Theme.muted; height: Theme.px(24); verticalAlignment: Text.AlignVCenter }
            }
        }
    }

    Rectangle {     // short messages at the bottom of the window
        id: toast
        property string text
        readonly property string shown: ember.busy || text
        anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: Theme.px(60) }
        width: Math.min(words.implicitWidth + Theme.px(56), parent.width * 0.8)
        height: words.height + Theme.px(30)
        radius: Theme.px(14)
        color: Theme.text
        visible: shown !== ""
        Txt { id: words; anchors.centerIn: parent; width: Math.min(implicitWidth, window.width * 0.8 - Theme.px(56)); text: toast.shown; color: Theme.coal; size: 18; font.weight: Font.DemiBold; wrapMode: Text.Wrap }
        Timer { id: toastTimer; interval: 5000; onTriggered: toast.text = "" }
        Accessible.role: Accessible.AlertMessage
        Accessible.name: shown
    }

    GameMenu {
        id: menu
        onDetails: (key) => window.details(key)
        onArtwork: (key, kind) => window.openArtwork(key, kind)
        onOptions: (key) => options.show(key)
        onFix: (key) => fix.show(key)
        onCollect: (game) => collections.show(game)
        onSaves: (game) => saves.show(game)
        onUninstall: (key) => installing.askRemove(key)
        onAchievements: (key) => window.openAchievements(key)
    }
    Picking { id: picking }
    AddGame { id: adding }
    GameOptions { id: options; onFix: (key) => fix.show(key) }
    FixGame { id: fix }
    Collections { id: collections }
    InstallGame { id: installing; onQueue: window.go(4); onStores: window.openSettings("Stores") }
    SignIn { id: signIn }
    HeroicImport { id: heroicImport; onStores: { heroicImport.close(); window.openSettings("Stores") } }
    EmulatorGuide { id: emulatorGuide; onGames: { emulatorGuide.close(); ember.library.choose("installed", ""); ember.library.choose("group", ""); ember.library.choose("store", "emulated"); window.go(1) } }
    SaveCopies { id: saves }
    Connections { target: ember.windows; function onTrouble(key) { fix.show(key, true) } }
    KeyDialog { id: keyDialog }
    Keyboard { id: keyboard }
    readonly property bool typing: activeFocusItem?.echoMode !== undefined      // a text box is highlighted

    Connections {
        target: ember
        function onMessage(text) { window.say(text) }
        function onRaiseWindow() { if (window.visibility === Window.Minimized) window.visibility = window.full ? Window.FullScreen : Window.Maximized; window.raise(); window.requestActivate() }
    }
    Binding { target: ember.pad; property: "menuOpen"; value: menu.visible }
    PointHandler { target: null; onActiveChanged: ember.pad.showHints(false) }     // a real click brings the keyboard hints back
    Connections {   // a game controller (see pad.py)
        target: ember.pad
        function onAction(name) {
            if (ember.idle.showing) { ember.idle.wake(); return }
            ember.idle.wake()
            if (keyboard.visible && name !== "accept") {
                if (name === "back") keyboard.close()
                else if (name === "menu") keyboard.erase()
                else if (name === "left_tab") keyboard.shift = !keyboard.shift && !keyboard.symbols
                else { keyboard.symbols = !keyboard.symbols; keyboard.shift = false }
            }
            else if (name === "accept" && window.typing) keyboard.show(window.activeFocusItem)
            else if (name === "accept") { if (!ember.pad.press(Qt.Key_Return)) ember.pad.press(Qt.Key_Space) }
            else if (menu.visible || window.sheets) { if (name === "back" || name === "menu") ember.pad.press(Qt.Key_Escape) }
            else if (name === "back") window.back()
            else if (name === "menu") ember.pad.press(Qt.Key_Menu)
            else {
                const now = Math.max(0, bar.order.indexOf(window.page)), step = name === "left_tab" ? bar.order.length - 1 : 1
                window.go(bar.order[(now + step) % bar.order.length])
            }
        }
        function onLook(push) { if (!window.sheets) window.current.look?.(push) }
    }
    Shortcut { sequence: "Ctrl+F"; onActivated: bar.search.forceActiveFocus() }
    Shortcut { sequences: ["F5", "Ctrl+R"]; onActivated: { ember.scan(); window.say("Scanning your launchers") } }
    Shortcut { sequence: "F11"; onActivated: ember.setSetting("full_screen", !window.full) }
    Shortcut { sequence: "Escape"; enabled: !window.sheets; onActivated: window.back() }
    Shortcut { sequence: "Ctrl+Q"; onActivated: window.close() }
    Showcase { anchors.fill: parent; z: 100 }
}
