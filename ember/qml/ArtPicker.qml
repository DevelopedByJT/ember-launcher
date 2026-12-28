import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Dialogs
import QtQuick.Layouts
import "."

// Choose a game's pictures: from SteamGridDB, from its website, or from this computer.
FocusScope {
    property bool padArea: true
    id: page
    readonly property var picker: ember.picker
    readonly property var state: picker.state
    readonly property var game: picker.game
    readonly property bool hasKey: ember.savedKeys.includes("steamgriddb_api_key")
    readonly property var kinds: [{ id: "cover", name: "Cover" }, { id: "hero", name: "Background" }, { id: "wide", name: "Wide picture" }]
    signal close()
    signal up()
    function takeFocus() { grid.forceActiveFocus() }

    // ---------------------------------------------------------------- What it looks like now
    Column {
        id: left
        anchors { left: parent.left; leftMargin: Theme.margin; top: parent.top; topMargin: Theme.px(112) }
        width: Theme.px(330)
        spacing: Theme.px(14)

        Btn { text: "Back"; size: 16; padding: Theme.px(8); leftPadding: Theme.px(18); onClicked: page.close() }
        Txt { text: page.game.name ?? ""; size: 28; font.weight: Font.Bold; width: parent.width; wrapMode: Text.Wrap; maximumLineCount: 3 }
        Card { game: page.game.name ? page.game : ({ name: "", cover: "", hero: "", wide: "", installed: true }); tall: Theme.px(300) }
        Image {
            width: parent.width
            height: Math.round(width * 620 / 1920)
            asynchronous: true
            source: Theme.picture(page.game.hero, width * Screen.devicePixelRatio, height * Screen.devicePixelRatio, Theme.radius * Screen.devicePixelRatio)
            visible: source != ""
        }
        Btn { text: "Choose from this PC"; width: parent.width; onClicked: file.open() }
        Btn {
            text: "Open the SteamGridDB website"
            width: parent.width
            visible: page.hasKey
            enabled: page.state.site_game > 0
            onClicked: ember.settings.one_click ? page.picker.openWebsite() : setUp.open()
        }
        Btn { text: "Use the automatic picture"; width: parent.width; quiet: true; onClicked: page.picker.useAutomatic(page.state.kind) }
    }
    FileDialog {
        id: file
        title: `Choose a picture for ${page.game.name ?? "this game"}`
        nameFilters: ["Pictures (*.jpg *.jpeg *.png *.webp)"]
        onAccepted: page.picker.useFile(page.state.kind, selectedFile)
    }

    // ---------------------------------------------------------------- SteamGridDB
    RowLayout {
        id: tabs
        anchors { left: left.right; leftMargin: Theme.px(48); right: parent.right; rightMargin: Theme.margin; top: left.top }
        spacing: Theme.px(8)
        Repeater {
            model: page.kinds
            Btn {
                required property var modelData
                text: modelData.name
                checked: page.state.kind === modelData.id
                onClicked: page.picker.setKind(modelData.id)
            }
        }
        Item { Layout.fillWidth: true }
        TextField {
            id: words
            visible: page.hasKey
            Layout.preferredWidth: Theme.px(330)
            Layout.preferredHeight: Theme.px(42)
            leftPadding: Theme.px(18)
            placeholderText: "Wrong game? Type its name"
            placeholderTextColor: Theme.muted
            color: Theme.text
            font.pixelSize: Theme.px(16)
            maximumLength: 100
            Accessible.name: "Search SteamGridDB"
            onAccepted: { page.picker.search(text); clear(); page.takeFocus() }
            background: Rectangle { radius: height / 2; color: Theme.ash; border { width: words.activeFocus ? Theme.px(3) : 1; color: words.activeFocus ? Theme.flame : Theme.cinder } }
        }
    }
    Flow {
        id: matches
        anchors { left: tabs.left; right: tabs.right; top: tabs.bottom; topMargin: visible ? Theme.px(14) : 0 }
        spacing: Theme.px(8)
        visible: page.state.options.length > 1
        height: visible ? implicitHeight : 0
        Repeater {
            model: page.state.options
            Btn {
                required property var modelData
                text: modelData.name
                size: 15; padding: Theme.px(6); leftPadding: Theme.px(14)
                checked: page.state.site_game === modelData.id
                onClicked: page.picker.chooseMatch(modelData.id)
            }
        }
    }
    GridView {
        id: grid
        // Width of one picture and its shape, for covers, backgrounds and wide pictures.
        readonly property var shape: ({ cover: [200, 1.5], hero: [470, 620 / 1920], wide: [320, 215 / 460] })[page.state.kind]
        readonly property int columns: Math.max(1, Math.floor(width / Theme.px(shape[0])))
        anchors { left: tabs.left; right: tabs.right; top: matches.bottom; topMargin: Theme.px(20); bottom: parent.bottom; bottomMargin: Theme.px(30) }
        clip: true
        focus: true
        interactive: false
        keyNavigationEnabled: true
        cellWidth: Math.floor((width - Theme.px(14)) / columns)
        cellHeight: Math.round((cellWidth - Theme.gap) * shape[1]) + Theme.gap
        cacheBuffer: Math.max(0, height)
        model: page.picker.results
        highlightMoveDuration: Theme.speed
        ScrollBar.vertical: ScrollBar { policy: grid.contentHeight > grid.height ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff }
        onContentYChanged: if (contentY + height * 2 > contentHeight) page.picker.loadMore()
        delegate: Item {
            id: tile
            required property var game      // here, one picture from the site
            required property int index
            readonly property bool chosen: GridView.isCurrentItem && grid.activeFocus
            readonly property bool saving: page.state.saving === game.key
            width: grid.cellWidth
            height: grid.cellHeight
            Rectangle {
                id: frame
                anchors { fill: parent; margins: Theme.gap / 2 }
                radius: Theme.radius
                color: Theme.ash
                Image {
                    anchors.fill: parent
                    asynchronous: true
                    source: Theme.picture(tile.game.preview, width * Screen.devicePixelRatio, height * Screen.devicePixelRatio, Theme.radius * Screen.devicePixelRatio)
                    opacity: tile.saving ? 0.35 : 1
                }
                Txt { anchors.centerIn: parent; text: tile.saving ? "Saving…" : ""; font.weight: Font.Bold }
                Rectangle {
                    anchors { fill: parent; margins: -Theme.px(3) }
                    radius: Theme.radius + Theme.px(3)
                    color: "transparent"
                    border { width: Theme.px(3); color: Theme.flame }
                    visible: hover.hovered || tile.chosen
                }
                HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
                TapHandler { onTapped: { grid.currentIndex = tile.index; page.picker.use(tile.game.key) } }
            }
        }
        Keys.onReturnPressed: if (currentItem) page.picker.use(currentItem.game.key)
        Keys.onEnterPressed: if (currentItem) page.picker.use(currentItem.game.key)
        Keys.onUpPressed: page.up()
        Keys.priority: Keys.AfterItem
    }
    Scroll { id: wheel; view: grid }
    function look(push) { wheel.push(push) }

    Txt {
        anchors.centerIn: grid
        visible: page.hasKey && text !== ""
        text: page.state.status
        size: 20
        color: Theme.muted
    }
    Column {
        anchors.centerIn: grid
        spacing: Theme.px(18)
        visible: !page.hasKey
        Txt { anchors.horizontalCenter: parent.horizontalCenter; text: "Pick from thousands of pictures"; size: 26; font.weight: Font.Bold }
        Txt { anchors.horizontalCenter: parent.horizontalCenter; text: "SteamGridDB is free, but it needs a key from your account there."; color: Theme.muted }
        Btn { anchors.horizontalCenter: parent.horizontalCenter; text: "Add your key"; main: true; width: Theme.px(240); onClicked: keyDialog.askSteamGridDB() }
    }

    WebsiteSetUp { id: setUp }
}
