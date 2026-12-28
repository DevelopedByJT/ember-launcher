import QtQuick
import QtQuick.Controls.Basic
import "."

FocusScope {
    id: library
    property bool padArea: true
    readonly property bool list: ember.settings.library_view === "list"
    readonly property var view: list ? column : grid
    readonly property var game: view.currentItem?.game ?? null
    readonly property var filters: ember.library.filters
    signal menu(var game)
    signal addGame()
    signal setUpEmulators()
    signal options(string key)
    signal up()

    function takeFocus() { view.forceActiveFocus() }
    function choose(index) { view.currentIndex = Math.max(0, Math.min(view.count - 1, index)) }
    function ensureChosen() { if (view.currentIndex < 0) choose(0) }
    function show(key) { choose(ember.library.find(key)); if (!list) grid.positionViewAtIndex(grid.currentIndex, GridView.Contain) }
    function play() { if (game) ember.play(game.key) }
    property string lastKey: ""     // so your place is kept when the list changes
    onGameChanged: if (game) { lastKey = game.key; ember.selected(game.key) }
    onListChanged: { const key = (list ? grid : column).currentItem?.game.key; if (key) Qt.callLater(show, key); if (activeFocus) takeFocus() }

    Backdrop { anchors.fill: parent; game: library.game; soften: !library.list }

    Flow {
        id: chips
        anchors { top: parent.top; topMargin: Theme.px(108); left: parent.left; right: tools.left; leftMargin: Theme.margin; rightMargin: Theme.gap }
        spacing: Theme.px(8)
        component Chip: Btn {
            property string name
            property string value
            size: 16
            padding: Theme.px(8)
            leftPadding: Theme.px(16)
            checked: library.filters[name] === value
            onClicked: ember.library.choose(name, checked && value ? "" : value)
        }
        Btn {
            text: `All ${ember.total}`
            size: 16; padding: Theme.px(8); leftPadding: Theme.px(16)
            checked: !library.filters.store && !library.filters.installed && !library.filters.group
            onClicked: ["store", "installed", "group"].forEach(name => ember.library.choose(name, ""))
        }
        Chip { text: "Installed"; name: "installed"; value: "yes" }
        Chip { text: "Not installed"; name: "installed"; value: "no" }
        Repeater {
            model: ember.collections
            Chip { required property var modelData; text: `${modelData.name === "Favourites" ? "♥  " : ""}${modelData.name} ${modelData.count}`; name: "group"; value: modelData.name }
        }
        Item { width: Theme.px(14); height: 1 }
        Repeater {
            model: ember.stores
            Chip { required property var modelData; text: modelData.count ? `${modelData.name} ${modelData.count}` : modelData.name; name: "store"; value: modelData.id }
        }
    }
    Row {
        id: tools
        anchors { top: chips.top; right: parent.right; rightMargin: Theme.margin }
        spacing: Theme.px(8)
        Btn { text: "Add a game"; size: 16; padding: Theme.px(8); leftPadding: Theme.px(16); onClicked: library.addGame() }
        Btn {
            readonly property var names: ({ name: "Sorted by name", recent: "Sorted by last played", size: "Sorted by size" })
            text: names[library.filters.sort]
            size: 16; padding: Theme.px(8); leftPadding: Theme.px(16)
            onClicked: ember.library.choose("sort", { name: "recent", recent: "size", size: "name" }[library.filters.sort])
        }
        Btn {
            text: library.list ? "Show as grid" : "Show as list"
            size: 16; padding: Theme.px(8); leftPadding: Theme.px(16)
            onClicked: ember.setSetting("library_view", library.list ? "grid" : "list")
        }
    }

    // One place in the grid or list, with a little room for the card's ring.
    component Slot: Item {
        id: slot
        required property var game
        required property int index
        property Item view
        property alias tall: card.tall
        readonly property bool chosen: view.currentIndex === index
        z: chosen ? 1 : 0
        Card {
            id: card
            x: Theme.px(5)
            game: slot.game
            selected: slot.chosen
            TapHandler {
                acceptedButtons: Qt.LeftButton
                onTapped: { slot.view.currentIndex = slot.index; slot.view.forceActiveFocus() }
                onDoubleTapped: ember.play(slot.game.key)
            }
            TapHandler {
                acceptedButtons: Qt.RightButton
                onTapped: { slot.view.currentIndex = slot.index; library.menu(slot.game) }
            }
        }
    }

    GridView {
        id: grid
        readonly property int columns: Math.max(1, Math.floor(width / Theme.px(188)))
        readonly property int tall: Math.round((cellWidth - Theme.gap) * 1.5)
        anchors { top: chips.bottom; topMargin: Theme.px(20); bottom: parent.bottom; bottomMargin: Theme.px(56); left: parent.left; leftMargin: Theme.margin; right: gridInfo.left; rightMargin: Theme.px(20) }
        // Room for the glow and ring around cards at the edges.
        topMargin: Theme.px(6); leftMargin: 0
        visible: !library.list
        focus: !library.list
        clip: true
        cellWidth: Math.floor(width / columns)
        cellHeight: tall + Theme.gap
        model: ember.library
        cacheBuffer: Math.max(0, height)
        boundsBehavior: Flickable.StopAtBounds
        highlightMoveDuration: Theme.speed
        interactive: false          // the wheel moves the page; only a click or arrow key picks a game
        keyNavigationEnabled: true
        activeFocusOnTab: true
        ScrollBar.vertical: ScrollBar { policy: grid.contentHeight > grid.height ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff }
        delegate: Slot { view: grid; tall: grid.tall; width: grid.cellWidth; height: grid.cellHeight }
        // At the end of a row, right goes to the game's details instead of the next row down.
        Keys.onRightPressed: (event) => { event.accepted = (currentIndex + 1) % columns === 0 || currentIndex === count - 1; if (event.accepted) ember.pad.go("right") }
        Keys.onLeftPressed: (event) => event.accepted = currentIndex % columns === 0
    }
    InfoPanel {
        id: gridInfo
        anchors { top: grid.top; bottom: grid.bottom; right: parent.right; rightMargin: Theme.margin }
        width: Math.min(Theme.px(500), library.width * 0.34)
        opacity: library.list ? 0 : 1
        visible: opacity > 0 && game !== null
        game: library.game
        tall: true
        onPlay: library.play()
        onOptions: library.options(library.game.key)
    }

    // List view: an endless loop. The chosen game always sits in second place and
    // the others turn around it, so there's never a gap at the top.
    PathView {
        id: column
        readonly property int tall: Theme.px(258)
        readonly property int step: tall + Theme.gap
        readonly property int fits: Math.ceil(height / step)
        readonly property int spare: count > fits + 1 ? 1 : 0      // one waiting out of sight above
        readonly property int slots: Math.max(1, Math.min(count, fits + 2))
        readonly property int place: count > 1 ? 1 : 0
        anchors { top: grid.top; bottom: grid.bottom; left: parent.left; leftMargin: Theme.margin }
        width: Math.round(tall * 2 / 3) + Theme.px(60)
        visible: library.list
        focus: library.list
        clip: true
        model: ember.library
        pathItemCount: slots
        path: Path {
            startX: column.width / 2
            startY: column.tall / 2 + Theme.px(6) - column.spare * column.step
            PathLine { relativeX: 0; relativeY: Math.max(1, column.slots * column.step) }
        }
        preferredHighlightBegin: Math.min(0.999, (column.spare + column.place) / column.slots)
        preferredHighlightEnd: preferredHighlightBegin
        highlightRangeMode: PathView.StrictlyEnforceRange
        highlightMoveDuration: Theme.speed
        snapMode: PathView.SnapToItem
        activeFocusOnTab: true
        delegate: Slot { view: column; tall: column.tall; width: column.width; height: column.tall }
        Keys.onDownPressed: incrementCurrentIndex()
        Keys.onUpPressed: decrementCurrentIndex()
    }
    InfoPanel {
        anchors { left: column.right; top: column.top; topMargin: Theme.px(150) }
        width: Math.min(Theme.px(880), library.width - x - Theme.margin)
        height: Math.min(snugHeight, column.height - Theme.px(150))
        Behavior on height { NumberAnimation { duration: Theme.speed; easing.type: Easing.OutCubic } }
        opacity: library.list ? 1 : 0
        visible: opacity > 0 && game !== null
        game: library.game
        onPlay: library.play()
        onOptions: library.options(library.game.key)
    }
    function look(push) { if (!list) wheel.push(push) }
    Scroll { id: wheel; view: grid; enabled: !library.list; speed: 0.42 * ember.settings.library_speed }
    Wheel { enabled: library.list; onStep: (by) => { if (column.count) column.currentIndex = ((column.currentIndex + by) % column.count + column.count) % column.count } }

    Column {        // nothing to show, and what to do about it
        id: empty
        readonly property string kind: library.filters.search || ember.stores.find(store => store.id === library.filters.store)?.count ? "" : library.filters.store
        anchors.centerIn: parent
        visible: library.view.count === 0
        spacing: Theme.px(14)
        Txt {
            anchors.horizontalCenter: parent.horizontalCenter
            text: ({ windows: "No Windows games yet", emulated: "No console games yet" })[empty.kind]
                  ?? (library.filters.search ? `No games match “${library.filters.search}”` : "No games here. Try the All button above.")
            size: 26; font.weight: Font.Bold
        }
        Txt {
            anchors.horizontalCenter: parent.horizontalCenter
            visible: text
            text: ({ windows: "Add your own game from its .exe file or installer.", emulated: "Tell Ember where your console games are, and they show up here." })[empty.kind] ?? ""
            size: 18; color: Theme.muted
        }
        Row {
            anchors.horizontalCenter: parent.horizontalCenter
            visible: ["windows", "emulated"].includes(empty.kind)
            topPadding: Theme.px(8)
            spacing: Theme.px(10)
            Btn { main: true; text: empty.kind === "windows" ? "Add a game" : "Set up consoles"; leftPadding: Theme.px(28); onClicked: empty.kind === "windows" ? library.addGame() : library.setUpEmulators() }
            Btn { visible: empty.kind === "emulated"; text: "Help"; onClicked: emulatorGuide.show("") }
        }
    }

    Keys.onReturnPressed: play()
    Keys.onEnterPressed: play()
    Keys.onMenuPressed: if (game) menu(game)
    Keys.onUpPressed: if (!ember.pad.go("up")) up()
    Connections {
        target: ember.library
        function onModelReset() { Qt.callLater(library.show, library.lastKey) }
        function onChanged() { Qt.callLater(library.ensureChosen) }     // after a search or filter
    }
}
