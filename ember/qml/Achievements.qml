import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "."

// Your real achievements: games on the left, the chosen game's list on the right.
FocusScope {
    id: page
    property bool padArea: true
    property string store: ""       // show one launcher's games only
    property string only: ""        // "done", "left" or everything
    property string wanted: ""      // the game to open, chosen from somewhere else
    readonly property var detail: ember.achievements.detail
    readonly property var game: detail.game ?? ({})
    readonly property string first: ember.achievements.first
    readonly property var shown: (detail.list ?? []).filter(entry => !only || entry.done === (only === "done"))
    readonly property bool left_: detail.done < detail.total
    signal up()
    signal setUp()
    Keys.onUpPressed: if (!ember.pad.go("up")) up()
    function takeFocus() {
        for (let i = 0; i < picks.count; i++) if (picks.itemAt(i).chosen) return picks.itemAt(i).forceActiveFocus(Qt.TabFocusReason)
        page.forceActiveFocus()
    }
    function show(key) { wanted = key }
    function choose(key) { only = ""; ember.achievements.choose(key); wall.positionViewAtBeginning() }
    function look(push) { rightWheel.push(push) }
    onVisibleChanged: {
        if (!visible) return
        ember.achievements.open()
        const key = wanted || game.key || first
        wanted = ""
        if (key) choose(key)
    }
    onFirstChanged: if (visible && !game.key && first) Qt.callLater(choose, first)

    component Bar: Rectangle {
        property real share: 0
        height: Theme.px(6); radius: height / 2; color: Theme.cinder
        Rectangle { visible: parent.share > 0; width: Math.max(height, parent.width * parent.share); height: parent.height; radius: height / 2; color: parent.share >= 1 ? Theme.flame : Theme.ember }
    }

    // ---------------------------------------------------------------- Games
    Item {
        id: side
        anchors { left: parent.left; leftMargin: Theme.margin; top: parent.top; topMargin: Theme.px(112); bottom: parent.bottom; bottomMargin: Theme.px(24) }
        width: Math.min(Theme.px(470), page.width * 0.32)
        Flow {
            id: chips
            width: parent.width
            spacing: Theme.px(8)
            visible: ember.achievements.stores.length > 1
            Repeater {
                model: [{ id: "", name: "All" }, ...ember.achievements.stores]
                Btn { required property var modelData; size: 16; padding: Theme.px(8); leftPadding: Theme.px(16); text: modelData.name; checked: page.store === modelData.id; onClicked: { page.store = modelData.id; left.contentY = 0 } }
            }
        }
        Pick {
            id: gameOrder
            visible: picks.count > 1
            anchors { top: chips.visible ? chips.bottom : parent.top; topMargin: chips.visible ? Theme.px(12) : 0 }
            width: list.width; implicitHeight: Theme.px(42)
            Accessible.name: "Sort your games"
            model: [{ name: "Last played first", path: "recent" }, { name: "Nearest to finished first", path: "most" }, { name: "Least finished first", path: "least" }, { name: "A to Z", path: "name" }]
            current: ember.settings.achievement_games
            onChosen: (path) => { ember.setSetting("achievement_games", path); left.contentY = 0 }
        }
        Flickable {
            id: left
            anchors { top: gameOrder.visible ? gameOrder.bottom : chips.visible ? chips.bottom : parent.top; topMargin: gameOrder.visible || chips.visible ? Theme.px(14) : 0; bottom: checking.top; left: parent.left; right: parent.right }
            contentHeight: list.height + Theme.px(20)
            clip: true
            interactive: false
            ScrollBar.vertical: ScrollBar { policy: left.contentHeight > left.height + 2 ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff }
            Column {
                id: list
                width: parent.width - Theme.px(16)
                spacing: Theme.px(4)
                Repeater {
                    id: picks
                    model: ember.achievements.games
                    Btn {
                        id: entry
                        required property var game
                        readonly property bool chosen: page.game.key === game.key
                        visible: !page.store || page.store === game.store
                        width: list.width
                        padding: Theme.px(10); leftPadding: Theme.px(10)
                        text: game.name
                        onClicked: { page.choose(game.key); forceActiveFocus(Qt.MouseFocusReason) }
                        contentItem: Row {
                            spacing: Theme.px(16)
                            Image {
                                id: cover
                                width: Theme.px(44); height: Theme.px(66)
                                asynchronous: true
                                source: Theme.picture(entry.game.cover, width * Screen.devicePixelRatio, height * Screen.devicePixelRatio, Theme.px(6) * Screen.devicePixelRatio)
                                Rectangle { anchors.fill: parent; z: -1; radius: Theme.px(6); color: Theme.cinder }
                            }
                            Column {
                                width: parent.width - cover.width - parent.spacing
                                anchors.verticalCenter: parent.verticalCenter
                                spacing: Theme.px(7)
                                Txt { text: entry.game.name; size: 18; font.weight: Font.DemiBold; width: parent.width }
                                RowLayout {
                                    width: parent.width
                                    Txt { text: entry.game.storeName; size: 15; color: Theme.muted; Layout.fillWidth: true }
                                    Txt { text: entry.game.total ? `${entry.game.done} of ${entry.game.total}` : ""; size: 15; color: Theme.muted }
                                }
                                Bar { width: parent.width; share: entry.game.share; color: entry.chosen ? Theme.hover : Theme.cinder }
                            }
                        }
                        background: Rectangle {
                            radius: Theme.radius
                            color: entry.chosen ? Theme.cinder : entry.lit ? Theme.ash : "transparent"
                            border { width: entry.visualFocus ? Theme.px(3) : 0; color: Theme.flame }
                        }
                        onActiveFocusChanged: if (activeFocus) leftWheel.moveTo(y + height / 2 - left.height / 2)
                    }
                }
            }
        }
        Txt {
            id: checking
            anchors { bottom: parent.bottom; left: parent.left; right: parent.right }
            height: visible ? Theme.px(34) : 0
            verticalAlignment: Text.AlignBottom
            visible: ember.achievements.checking > 0
            text: `Checking ${ember.achievements.checking} more game${ember.achievements.checking === 1 ? "" : "s"}…`
            size: 15; color: Theme.muted
        }
        Scroll { id: leftWheel; view: left }
    }

    // ---------------------------------------------------------------- One game's list
    Item {
        anchors { left: side.right; leftMargin: Theme.px(44); right: parent.right; rightMargin: Theme.margin; top: side.top; bottom: side.bottom }

        GridView {      // only the achievements you can see are drawn, because some games have hundreds
            id: wall
            readonly property int columns: width > Theme.px(860) ? 2 : 1
            anchors { fill: parent; rightMargin: -Theme.gap }
            visible: !!page.game.key
            clip: true
            interactive: false
            boundsBehavior: Flickable.StopAtBounds
            cellWidth: Math.floor((width - Theme.px(20)) / columns)
            cellHeight: Theme.px(124) + Theme.gap
            cacheBuffer: Theme.px(600)
            model: page.shown
            ScrollBar.vertical: ScrollBar { rightPadding: Theme.gap; policy: wall.contentHeight > wall.height + 2 ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff }

            header: Column {
                width: wall.width - Theme.px(20) - Theme.gap
                spacing: Theme.px(22)
                bottomPadding: Theme.px(22)

                Rectangle {     // the game, and how far you've got
                    width: parent.width
                    height: Theme.px(230)
                    radius: Theme.radius
                    color: Theme.ash
                    Image {
                        anchors.fill: parent
                        asynchronous: true
                        opacity: 0.4
                        readonly property string wide: page.game.hero || page.game.wide || ""     // no wide picture? a soft blur of the cover
                        source: Theme.picture(wide || page.game.cover || "", width * Screen.devicePixelRatio, height * Screen.devicePixelRatio, Theme.radius * Screen.devicePixelRatio, wide ? "" : "blur")
                    }
                    Column {
                        anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: Theme.px(28) }
                        spacing: Theme.px(12)
                        Txt { text: page.game.name ?? ""; size: 34; font.weight: Font.Bold; width: parent.width }
                        RowLayout {
                            width: parent.width
                            Txt { text: page.detail.total ? `${page.detail.done} of ${page.detail.total} achievements` : page.game.storeName ?? ""; size: 20; font.weight: Font.DemiBold; Layout.fillWidth: true }
                            Txt { visible: page.detail.total > 0; text: page.left_ ? `${Math.floor(100 * page.detail.done / page.detail.total)}%` : "All done!"; size: 20; font.weight: Font.Bold; color: Theme.flame }
                        }
                        Bar { width: parent.width; height: Theme.px(10); share: page.detail.total ? page.detail.done / page.detail.total : 0; color: Qt.alpha(Theme.coal, 0.7) }
                    }
                }
                RowLayout {
                    width: parent.width
                    spacing: Theme.px(8)
                    visible: page.detail.total > 0
                    Repeater {
                        model: [["", "All"], ["done", `Unlocked ${page.detail.done}`], ["left", `Still to get ${page.detail.total - page.detail.done}`]]
                        Btn { required property var modelData; size: 16; padding: Theme.px(8); leftPadding: Theme.px(16); text: modelData[1]; checked: page.only === modelData[0]; onClicked: page.only = modelData[0] }
                    }
                    Item { Layout.fillWidth: true }
                    Pick {
                        implicitWidth: Theme.px(240); implicitHeight: Theme.px(42)
                        Accessible.name: "Sort these achievements"
                        model: [{ name: "Newest first", path: "new" }, { name: "Oldest first", path: "old" }, { name: "Rarest first", path: "rare" }, { name: "Most common first", path: "common" },
                                ...(page.detail.scored ? [{ name: "Highest score first", path: "score" }] : [])]
                        current: ember.settings.achievement_order
                        onChosen: (path) => { ember.setSetting("achievement_order", path); wall.positionViewAtBeginning() }
                    }
                }
                Column {        // nothing to show, and why
                    visible: !page.detail.total
                    width: parent.width
                    spacing: Theme.px(16)
                    Txt {
                        width: parent.width; wrapMode: Text.Wrap; size: 20; lineHeight: 1.3
                        text: page.detail.waiting ? "Getting your achievements…" : page.detail.problem || (page.detail.checked ? "This game doesn't have any achievements." : "Getting your achievements…")
                    }
                    Row {
                        spacing: Theme.px(10)
                        visible: !page.detail.waiting && page.detail.problem !== ""
                        Btn { text: "Try again"; onClicked: ember.achievements.tryAgain() }
                        Btn { visible: page.detail.problem.includes("Settings"); text: "Open Settings"; onClicked: page.setUp() }
                    }
                }
                Txt { visible: page.detail.total > 0 && page.shown.length === 0; text: page.only === "done" ? "None unlocked yet. Your first one will show here." : "Nothing left. You've unlocked them all!"; size: 19 }
            }
            delegate: Item {
                id: cell
                required property var modelData
                width: wall.cellWidth; height: wall.cellHeight
                Rectangle {
                    id: tile
                    readonly property var modelData: cell.modelData
                    readonly property string code: ember.achievements.pictures[modelData.picture] ?? ""
                    width: wall.cellWidth - Theme.gap
                    height: Theme.px(124)
                    radius: Theme.radius
                    Component.onCompleted: ember.achievements.picture(modelData.picture)
                    color: modelData.done ? Theme.ash : Qt.alpha(Theme.ash, 0.55)
                    Rectangle {
                        id: badge
                        x: Theme.px(16); anchors.verticalCenter: parent.verticalCenter
                        width: Theme.px(84); height: width; radius: Theme.px(10)
                        color: Theme.cinder
                        Image {
                            anchors.fill: parent
                            asynchronous: true
                            opacity: tile.modelData.done ? 1 : 0.45
                            source: tile.code ? Theme.picture(tile.code, width * Screen.devicePixelRatio, height * Screen.devicePixelRatio, Theme.px(10) * Screen.devicePixelRatio) : ""
                        }
                    }
                    Column {
                        anchors { left: badge.right; right: parent.right; margins: Theme.px(18); verticalCenter: parent.verticalCenter }
                        spacing: Theme.px(4)
                        Txt { text: tile.modelData.name; size: 18; font.weight: Font.DemiBold; width: parent.width; color: tile.modelData.done ? Theme.text : Theme.muted }
                        Txt { text: tile.modelData.text || (tile.modelData.done ? "" : "A secret until you unlock it"); visible: text; size: 15; color: Theme.muted; width: parent.width; wrapMode: Text.Wrap; maximumLineCount: 2 }
                        Bar { visible: !tile.modelData.done && tile.modelData.progress > 0; width: parent.width; share: tile.modelData.progress }
                        Row {
                            spacing: Theme.px(16)
                            Txt { visible: tile.modelData.when > 0; text: Qt.formatDate(new Date(tile.modelData.when * 1000), "d MMM yyyy"); size: 14; font.weight: Font.Medium; color: Theme.flame }
                            Txt { visible: tile.modelData.score !== ""; text: tile.modelData.score; size: 14; color: Theme.muted }
                            Txt { visible: tile.modelData.percent !== null && tile.modelData.percent !== undefined; text: `${tile.modelData.percent}% of players`; size: 14; color: Theme.muted }
                        }
                    }
                }
            }
            footer: Item { width: 1; height: Theme.px(30) }
        }
        Scroll { id: rightWheel; view: wall }

        Column {        // nothing found in any launcher yet
            anchors.centerIn: parent
            width: Math.min(parent.width, Theme.px(620))
            spacing: Theme.px(16)
            visible: !page.game.key
            Txt { text: ember.achievements.checking ? "Getting your achievements…" : "No achievements yet"; size: 28; font.weight: Font.Bold; width: parent.width }
            Txt { visible: !ember.achievements.checking; width: parent.width; wrapMode: Text.Wrap; size: 18; color: Theme.muted; lineHeight: 1.3
                text: "Sign in to Steam to see them here. Games from Nexus, Epic and GOG show up too, once you're signed in to each." }
            Btn { visible: !ember.achievements.checking; main: true; text: "Sign in to Steam"; onClicked: page.setUp() }
        }
    }
}
