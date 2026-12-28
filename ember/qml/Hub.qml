import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "."

// The bottom half of Home: a section made for the launcher you picked.
//
// feeds.py decides what goes in it. Each part names a layout ("kind") below, so every
// launcher looks different without needing its own page.
Item {
    id: hub
    readonly property var state_: ember.hub.state
    readonly property string name: state_.name ?? ""
    readonly property color accent: ({ Steam: "#66c0f4", Heroic: "#4fd3e8", Lutris: "#ffb02e", Nexus: "#7fd18b", Emulators: "#c3a6ff" })[name] ?? Theme.flame
    readonly property color tint: ({ Steam: "#14304a", Heroic: "#123f4d", Lutris: "#4a2f10", Nexus: "#143d25", Emulators: "#2d1f4d" })[name] ?? "#4a2412"
    signal menu(var game)
    signal details(string key)
    signal addGame()
    signal setUpEmulators()
    signal up()
    signal reveal(real y)       // asks Home to scroll something into view

    implicitHeight: parts.y + parts.height + Theme.px(90)
    function takeFocus() { if (!focusFrom(0, 1)) (pages.itemAt(0) ?? open).forceActiveFocus(Qt.TabFocusReason) }
    function focusFrom(index, by) {     // the next part that can be moved through with the keyboard
        for (let i = index; i >= 0 && i < rows.count; i += by) {
            const part = rows.itemAt(i)?.item
            if (part?.visible && part.takeFocus) { part.takeFocus(); reveal(parts.y + rows.itemAt(i).y); return true }
        }
        return false
    }

    Rectangle {     // the launcher's own colour, fading into the page
        width: parent.width
        height: Theme.px(560)
        gradient: Gradient {
            GradientStop { position: 0; color: Qt.alpha(hub.tint, 0) }
            GradientStop { position: 0.18; color: hub.tint }
            GradientStop { position: 1; color: Qt.alpha(hub.tint, 0) }
        }
    }

    RowLayout {
        id: header
        anchors { left: parent.left; right: parent.right; top: parent.top; margins: Theme.margin; topMargin: Theme.px(64) }
        spacing: Theme.px(18)
        Image {
            source: hub.name ? `../assets/logos/${hub.name.toLowerCase()}.png` : ""
            Layout.preferredWidth: Theme.px(64); Layout.preferredHeight: Theme.px(64)
            fillMode: Image.PreserveAspectFit
            mipmap: true
        }
        Column {
            Layout.fillWidth: true
            spacing: Theme.px(2)
            Txt { text: hub.name === "Windows" ? "Windows games" : hub.name; size: 34; font.weight: Font.Bold; width: parent.width }
            Txt { text: hub.state_.about ?? ""; size: 18; color: Theme.muted; width: parent.width }
        }
        Repeater {
            id: pages
            model: hub.state_.pages ?? []
            Btn {
                required property var modelData
                text: modelData.label
                onClicked: ember.hub.open(modelData.link)
                Keys.onUpPressed: hub.up()
                Keys.onDownPressed: hub.focusFrom(0, 1)
            }
        }
        Btn {
            id: tool
            visible: hub.name === "Windows" && ember.hasProtonTool
            text: "Get more Proton versions"
            onClicked: ember.openProtonTool()
        }
        Btn { visible: hub.name === "Heroic" && ember.heroic.ready > 0; text: "Bring games into Ember"; onClicked: heroicImport.show(); Keys.onUpPressed: hub.up(); Keys.onDownPressed: hub.focusFrom(0, 1) }
        Btn { visible: hub.name === "Emulators"; text: "Help"; onClicked: emulatorGuide.show(""); Keys.onUpPressed: hub.up(); Keys.onDownPressed: hub.focusFrom(0, 1) }
        Btn {
            id: open
            main: true
            text: ({ Windows: "Add a game", Emulators: "Set up consoles" })[hub.name] ?? `Open ${hub.name}`
            leftPadding: Theme.px(28)
            onClicked: hub.name === "Windows" ? hub.addGame() : hub.name === "Emulators" ? hub.setUpEmulators() : ember.openLauncher(hub.name)
            Keys.onUpPressed: hub.up()
            Keys.onDownPressed: hub.focusFrom(0, 1)
        }
    }

    Column {
        id: parts
        y: header.y + header.height + Theme.px(44)
        width: parent.width
        spacing: Theme.px(50)

        Repeater {
            id: rows
            model: ember.hub.sections
            Loader {
                id: loader
                required property var game      // one part, as made by feeds.section()
                required property int index
                readonly property var part: game
                width: parts.width
                visible: part.kind !== "games" || ember.hub.games.count > 0
                sourceComponent: ({ deal: deal, cinema: cinema, gifts: gifts, wide: strip, tall: strip, tiles: tiles, games: games })[part.kind]
                Keys.onUpPressed: if (!hub.focusFrom(index - 1, -1)) open.forceActiveFocus(Qt.TabFocusReason)
                Keys.onDownPressed: hub.focusFrom(index + 1, 1)
            }
        }
        Column {
            x: Theme.margin
            spacing: Theme.px(14)
            visible: (hub.state_.loading || hub.state_.problem) ?? false
            Txt { text: hub.state_.loading ? `Looking at what's new for ${hub.name}…` : hub.state_.problem ?? ""; size: 20; color: Theme.muted }
            Btn { text: "Try again"; visible: !hub.state_.loading; onClicked: ember.hub.refresh() }
        }
        Column {
            x: Theme.margin
            spacing: Theme.px(8)
            visible: ["Windows", "Emulators"].includes(hub.name) && ember.hub.games.count === 0
            Txt { text: "Nothing here yet"; size: 26; font.weight: Font.Bold }
            Txt { text: hub.name === "Windows" ? "Press Add a game, then choose a game's .exe file or its installer." : "Press Set up consoles, then choose the folders your games are in."; size: 18; color: Theme.muted }
        }
    }

    component Heading: Column {
        required property var part
        x: Theme.margin
        spacing: Theme.px(3)
        Txt { text: parent.part.title; size: 26; font.weight: Font.Bold }
        Txt { text: parent.part.hint; size: 16; color: Theme.muted; visible: text }
    }

    // Steam: one big saving, with news about your own games beside it.
    Component {
        id: deal
        Item {
            id: big
            readonly property var part: parent?.part ?? ({ cards: [{}], side: [] })
            readonly property var item: part.cards[0]
            readonly property bool news: (part.side ?? []).length > 0
            width: parent?.width ?? 0
            height: Theme.px(452)
            function takeFocus() { offer.forceActiveFocus() }
            Rectangle {
                id: offer
                x: Theme.margin
                width: big.news ? Math.round((parent.width - 2 * Theme.margin) * 0.56) : parent.width - 2 * Theme.margin
                height: parent.height
                radius: Theme.px(16)
                color: Theme.ash
                activeFocusOnTab: true
                Keys.onReturnPressed: ember.hub.open(big.item.link)
                Keys.onRightPressed: stories.itemAt(0)?.forceActiveFocus(Qt.TabFocusReason)
                Image {
                    anchors.fill: parent
                    asynchronous: true
                    source: Theme.picture(ember.hub.pictures[big.item.image], width * Screen.devicePixelRatio, height * Screen.devicePixelRatio, offer.radius * Screen.devicePixelRatio)
                }
                Rectangle {
                    anchors.fill: parent
                    radius: parent.radius
                    gradient: Gradient {
                        GradientStop { position: 0.35; color: "transparent" }
                        GradientStop { position: 1; color: "#f2100a08" }
                    }
                }
                Column {
                    anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: Theme.px(28) }
                    spacing: Theme.px(8)
                    Txt { text: big.part.title; size: 17; color: hub.accent; font.weight: Font.DemiBold }
                    Txt { text: big.item.title ?? ""; size: 36; font.weight: Font.Bold; width: parent.width }
                    Row {
                        spacing: Theme.px(12)
                        Badge { text: big.item.badge ?? ""; accent: hub.accent }
                        Txt { text: big.item.note ?? ""; size: 22; font.weight: Font.Bold }
                        Txt { text: big.item.was ?? ""; size: 17; color: Theme.muted; font.strikeout: true; height: Theme.px(28); verticalAlignment: Text.AlignVCenter }
                        Txt { text: big.item.text ?? ""; size: 17; color: Theme.muted; height: Theme.px(28); verticalAlignment: Text.AlignVCenter }
                    }
                }
                Rectangle { anchors { fill: parent; margins: -Theme.px(3) } radius: parent.radius + Theme.px(3); color: "transparent"; border { width: Theme.px(3); color: hub.accent } visible: over.hovered || offer.activeFocus }
                HoverHandler { id: over; cursorShape: Qt.PointingHandCursor }
                TapHandler { onTapped: ember.hub.open(big.item.link) }
            }
            Column {
                anchors { left: offer.right; leftMargin: Theme.px(40); right: parent.right; rightMargin: Theme.margin; top: parent.top }
                visible: big.news
                spacing: Theme.px(6)
                Txt { text: big.part.sideTitle ?? ""; size: 22; font.weight: Font.Bold; bottomPadding: Theme.px(8) }
                Repeater {
                    id: stories
                    model: big.part.side ?? []
                    Btn {
                        id: story
                        required property var modelData
                        required property int index
                        width: parent.width
                        quiet: true
                        text: modelData.title
                        leftPadding: Theme.px(14); padding: Theme.px(9)
                        onClicked: ember.hub.open(modelData.link)
                        Keys.onUpPressed: (event) => { if (index) stories.itemAt(index - 1).forceActiveFocus(Qt.TabFocusReason); else event.accepted = false }
                        Keys.onDownPressed: (event) => { if (index + 1 < stories.count) stories.itemAt(index + 1).forceActiveFocus(Qt.TabFocusReason); else event.accepted = false }
                        Keys.onLeftPressed: offer.forceActiveFocus()
                        background: Rectangle { radius: Theme.radius; color: story.lit ? Theme.cinder : "transparent"; border { width: story.visualFocus ? Theme.px(3) : 0; color: hub.accent } }
                        contentItem: Column {
                            spacing: Theme.px(2)
                            RowLayout {
                                width: parent.width
                                Txt { text: story.modelData.note; size: 15; color: hub.accent; font.weight: Font.DemiBold; Layout.fillWidth: true }
                                Txt { text: story.modelData.badge; size: 15; color: Theme.muted }
                            }
                            Txt { text: story.modelData.title; size: 18; font.weight: Font.DemiBold; width: parent.width }
                        }
                    }
                }
            }
        }
    }

    // Game Pass: the newest arrival, as wide as the window.
    Component {
        id: cinema
        Item {
            id: film
            readonly property var part: parent?.part ?? ({ cards: [{}] })
            readonly property var item: part.cards[0]
            width: parent?.width ?? 0
            height: Theme.px(470)
            function takeFocus() { look.forceActiveFocus(Qt.TabFocusReason) }
            Image {
                anchors.fill: parent
                asynchronous: true
                source: Theme.picture(ember.hub.pictures[film.item.image], width * Screen.devicePixelRatio, height * Screen.devicePixelRatio)
            }
            Rectangle {
                anchors.fill: parent
                gradient: Gradient {
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0; color: "#f0100a08" }
                    GradientStop { position: 0.4; color: "#b8100a08" }
                    GradientStop { position: 0.75; color: "transparent" }
                }
            }
            Column {
                anchors { left: parent.left; leftMargin: Theme.margin; verticalCenter: parent.verticalCenter }
                width: Math.min(Theme.px(680), parent.width * 0.5)
                spacing: Theme.px(14)
                Txt { text: film.part.title; size: 18; color: hub.accent; font.weight: Font.DemiBold }
                Txt { text: film.item.title ?? ""; size: 44; font.weight: Font.Bold; width: parent.width; wrapMode: Text.Wrap; maximumLineCount: 2 }
                Txt { text: film.item.text ?? ""; size: 18; width: parent.width; wrapMode: Text.Wrap; maximumLineCount: 3; lineHeight: 1.3 }
                Btn { id: look; text: "See it on Xbox"; onClicked: ember.hub.open(film.item.link) }
            }
        }
    }

    // Epic: this week's presents. The ones you can't have yet are faded.
    Component {
        id: gifts
        Item {
            id: week
            readonly property var part: parent?.part ?? ({ cards: [], title: "", hint: "" })
            width: parent?.width ?? 0
            height: line.y + line.height
            function takeFocus() { line.itemAtIndex_(0)?.forceActiveFocus() }
            Heading { id: heading; part: week.part }
            Row {
                id: line
                function itemAtIndex_(i) { return presents.itemAt(i) }
                x: Theme.margin
                y: heading.height + Theme.px(20)
                spacing: Theme.px(26)
                readonly property int count: Math.max(3, Math.min(6, week.part.cards.length))
                readonly property int each: Math.min(Theme.px(330), Math.floor((week.width - 2 * Theme.margin - (count - 1) * spacing) / count))
                Repeater {
                    id: presents
                    model: week.part.cards.slice(0, 6)
                    ShopCard {
                        required property var modelData
                        required property int index
                        width: line.each
                        shape: 4 / 3
                        item: modelData
                        accent: hub.accent
                        faded: modelData.text !== "now"
                        chosen: activeFocus
                        onOpened: ember.hub.open(modelData.link)
                        Keys.onReturnPressed: opened()
                        Keys.onLeftPressed: presents.itemAt(index - 1)?.forceActiveFocus()
                        Keys.onRightPressed: presents.itemAt(index + 1)?.forceActiveFocus()
                    }
                }
            }
        }
    }

    // A row of shop games to drag through, wide or tall.
    Component {
        id: strip
        Item {
            id: row
            readonly property var part: parent?.part ?? ({ cards: [], title: "", hint: "", kind: "wide" })
            readonly property bool tall: part.kind === "tall"
            readonly property bool priced: part.cards.some(card => card.note)
            width: parent?.width ?? 0
            height: list.y + list.height
            function takeFocus() { list.forceActiveFocus() }
            Heading { id: heading; part: row.part }
            ListView {
                id: list
                x: Theme.margin - Theme.px(3)
                y: heading.height + Theme.px(18)
                width: parent.width - x
                height: Theme.px(row.tall ? 300 : 164) + Theme.px(row.priced ? 62 : 40)
                leftMargin: Theme.px(3); rightMargin: Theme.margin
                topMargin: Theme.px(3)
                orientation: ListView.Horizontal
                spacing: Theme.px(20)
                model: row.part.cards
                highlightMoveDuration: Theme.speed
                cacheBuffer: Theme.px(1200)
                delegate: ShopCard {
                    required property var modelData
                    required property int index
                    width: Theme.px(row.tall ? 200 : 350)
                    shape: row.tall ? 1.5 : 215 / 460
                    item: modelData
                    accent: hub.accent
                    chosen: ListView.isCurrentItem && list.activeFocus
                    onOpened: { list.currentIndex = index; ember.hub.open(modelData.link) }
                }
                Keys.onReturnPressed: currentItem?.opened()
            }
        }
    }

    // Lutris: coloured tiles, like a drawer of things it can set up.
    Component {
        id: tiles
        Item {
            id: drawer
            readonly property var part: parent?.part ?? ({ cards: [], title: "", hint: "" })
            width: parent?.width ?? 0
            height: grid.y + grid.height
            function takeFocus() { all.itemAt(0)?.forceActiveFocus(Qt.TabFocusReason) }
            Heading { id: heading; part: drawer.part }
            GridLayout {
                id: grid
                x: Theme.margin
                y: heading.height + Theme.px(20)
                width: parent.width - 2 * Theme.margin
                columns: 3
                columnSpacing: Theme.px(16); rowSpacing: columnSpacing
                uniformCellWidths: true
                Repeater {
                    id: all
                    model: drawer.part.cards
                    Btn {
                        id: tile
                        required property var modelData
                        required property int index
                        text: modelData.title
                        Layout.fillWidth: true
                        Layout.preferredHeight: Theme.px(116)
                        leftPadding: Theme.px(24)
                        onClicked: ember.hub.open(modelData.link)
                        function near(event, step) { const next = all.itemAt(index + step); if (next) next.forceActiveFocus(Qt.TabFocusReason); else event.accepted = false }
                        Keys.onLeftPressed: (event) => near(event, -1)
                        Keys.onRightPressed: (event) => near(event, 1)
                        Keys.onUpPressed: (event) => near(event, -3)
                        Keys.onDownPressed: (event) => near(event, 3)
                        background: Rectangle {
                            radius: Theme.px(16)
                            color: tile.lit ? Qt.lighter(tile.modelData.colour, 1.25) : tile.modelData.colour
                            border { width: tile.visualFocus ? Theme.px(3) : 0; color: Theme.text }
                        }
                        contentItem: Column {
                            spacing: Theme.px(4)
                            topPadding: Theme.px(14)
                            Txt { text: tile.modelData.title; size: 23; font.weight: Font.Bold; width: parent.width }
                            Txt { text: tile.modelData.note; size: 16; width: parent.width; opacity: 0.85 }
                        }
                    }
                }
            }
        }
    }

    // Your own games from this launcher.
    Component {
        id: games
        CardRow {
            readonly property var part: parent?.part ?? ({ title: "" })
            width: parent?.width ?? 0
            title: part.title
            model: ember.hub.games
            onMenu: (game) => hub.menu(game)
            onOpened: (game) => hub.details(game.key)
            function takeFocus() { forceActiveFocus() }
        }
    }
}
