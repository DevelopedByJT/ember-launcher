import QtQuick
import QtQuick.Layouts
import "."

// Your play time, and your screenshots.
FocusScope {
    id: page
    property bool padArea: true
    property var pictures: null     // null until they've been looked for
    property int opened: -1         // the screenshot shown full size
    property string chosen: ""      // the game whose own stats are showing
    readonly property var all: ember.extras.activity
    readonly property var one: { all; return chosen ? ember.extras.played(chosen) : ({}) }      // looked up again whenever play time changes
    readonly property var game: one.game ?? null
    readonly property var facts: game ? one : all
    signal up()
    signal details(string key)
    Keys.onUpPressed: if (!ember.pad.go("up")) up()
    function takeFocus() { (top.itemAt(0) ?? shots.itemAt(0))?.forceActiveFocus(Qt.TabFocusReason) ?? page.forceActiveFocus() }
    function look(push) { wheel.push(push) }
    function goBack() {     // closes the picture or the game you're looking at. False if there's neither
        const was = opened
        opened = -1
        if (was >= 0) shots.itemAt(was)?.forceActiveFocus(Qt.TabFocusReason)
        else if (chosen) { chosen = ""; takeFocus() }
        else return false
        return true
    }
    function showFirst() { chosen = all.top[0]?.key ?? "" }
    function step(by) { opened = (opened + by + pictures.length) % pictures.length }
    onVisibleChanged: if (visible) ember.extras.findPictures(); else { opened = -1; chosen = "" }
    Connections { target: ember.extras; function onPicturesFound(found) { page.pictures = found } }

    Flickable {
        id: scroll
        anchors { fill: parent; topMargin: Theme.px(108); bottomMargin: Theme.px(24) }
        contentHeight: body.height + Theme.px(60)
        clip: true
        interactive: false
        boundsBehavior: Flickable.StopAtBounds

        Column {
            id: body
            x: Theme.margin
            width: parent.width - 2 * Theme.margin
            topPadding: Theme.px(16)
            spacing: Theme.px(40)

            RowLayout {
                width: parent.width
                spacing: Theme.px(64)

                Column {
                    Layout.fillWidth: true
                    Layout.alignment: Qt.AlignTop
                    spacing: Theme.px(8)
                    Item {      // one game: its cover, name and buttons
                        visible: page.game !== null
                        width: parent.width
                        height: Theme.px(186)
                        Image { id: cover; height: parent.height; width: Math.round(height * 2 / 3); asynchronous: true; source: Theme.picture(page.game?.cover, width * Screen.devicePixelRatio, height * Screen.devicePixelRatio, Theme.radius * Screen.devicePixelRatio)
                            Rectangle { anchors.fill: parent; z: -1; radius: Theme.radius; color: Theme.ash } }
                        Column {
                            anchors { left: cover.right; leftMargin: Theme.px(26); right: parent.right; verticalCenter: parent.verticalCenter }
                            spacing: Theme.px(6)
                            Txt { text: page.game?.name ?? ""; size: 34; font.weight: Font.Bold; width: parent.width }
                            Txt { text: [page.game?.storeName, page.game?.last ? page.game.played : ""].filter(Boolean).join("     "); size: 17; color: Theme.muted; width: parent.width }
                            Row {
                                topPadding: Theme.px(12)
                                spacing: Theme.px(10)
                                Btn { text: "Back to all games"; onClicked: page.goBack() }
                                Btn { visible: page.game?.installed ?? false; text: "Play"; onClicked: ember.play(page.chosen) }
                                Btn { text: "Show in Library"; onClicked: page.details(page.chosen) }
                            }
                        }
                    }
                    Grid {
                        id: tiles
                        visible: page.game !== null
                        width: parent.width
                        topPadding: Theme.px(14)
                        spacing: Theme.px(10)
                        columns: 3
                        Repeater {
                            model: page.one.tiles ?? []
                            Rectangle {
                                required property var modelData
                                width: (tiles.width - 2 * tiles.spacing) / 3
                                height: Theme.px(78)
                                radius: Theme.radius
                                color: Theme.ash
                                Column {
                                    anchors { left: parent.left; right: parent.right; leftMargin: Theme.px(18); rightMargin: Theme.px(10); verticalCenter: parent.verticalCenter }
                                    spacing: Theme.px(2)
                                    Txt { text: modelData.value || "–"; size: 22; font.weight: Font.Bold; color: modelData.value ? Theme.flame : Theme.muted; width: parent.width }
                                    Txt { text: modelData.label; size: 15; color: Theme.muted; width: parent.width }
                                }
                            }
                        }
                    }
                    Txt { visible: page.game === null; text: page.facts.most ? `${page.facts.week} played this week` : "Nothing counted yet"; size: 34; font.weight: Font.Bold }
                    Txt {
                        visible: page.game === null
                        text: page.all.most ? `${page.all.total} in total, across every launcher that keeps count`
                                              : `${page.all.total} in total so far. Ember starts counting each day from now, using your launchers' own play times.`
                        size: 17; color: Theme.muted; width: parent.width; wrapMode: Text.Wrap
                    }
                    Item { width: 1; height: Theme.px(14) }
                    Row {       // the last two weeks
                        id: chart
                        width: parent.width
                        spacing: Theme.px(10)
                        Repeater {
                            model: page.facts.days
                            Item {
                                id: day
                                required property var modelData
                                required property int index
                                width: (chart.width - 13 * chart.spacing) / 14
                                height: bar.top_ + Theme.px(90)
                                Txt { visible: day.index === 0 && page.game !== null && !page.facts.most; y: Theme.px(50); width: chart.width; horizontalAlignment: Text.AlignHCenter; text: "Not played in the last two weeks"; size: 17; color: Theme.muted }
                                Txt { anchors { horizontalCenter: parent.horizontalCenter; bottom: bar.top; bottomMargin: Theme.px(6) } visible: day.modelData.minutes > 0; text: day.modelData.minutes < 60 ? `${day.modelData.minutes}m` : `${(day.modelData.minutes / 60).toFixed(1).replace(".0", "")}h`; size: 15; font.weight: Font.DemiBold }
                                Rectangle {
                                    id: bar
                                    anchors { bottom: names.top; bottomMargin: Theme.px(10) }
                                    width: parent.width
                                    readonly property int top_: Theme.px(page.game ? 110 : 200)      // the tallest a bar can be
                                    height: Math.max(Theme.px(4), top_ * day.modelData.minutes / Math.max(60, page.facts.most))
                                    radius: Math.min(height / 2, Theme.px(6))
                                    color: !day.modelData.minutes ? Theme.cinder : over.hovered ? Theme.flame : Theme.ember
                                }
                                Column {
                                    id: names
                                    anchors { bottom: parent.bottom; horizontalCenter: parent.horizontalCenter }
                                    Txt { anchors.horizontalCenter: parent.horizontalCenter; text: day.modelData.day; size: 14; color: day.index === 13 ? Theme.text : Theme.muted; font.weight: day.index === 13 ? Font.Bold : Font.Normal }
                                    Txt { anchors.horizontalCenter: parent.horizontalCenter; text: day.modelData.date; size: 14; color: Theme.muted }
                                }
                                HoverHandler { id: over; onHoveredChanged: if (hovered) said.day = day.modelData; else if (said.day === day.modelData) said.day = null }
                            }
                        }
                    }
                    Txt { id: said; property var day: null; text: day?.games || " "; size: 16; color: Theme.muted; width: parent.width }
                    Txt {
                        visible: page.facts.waiting > 0
                        width: parent.width; wrapMode: Text.Wrap; size: 17; color: Theme.text; lineHeight: 1.3
                        text: `${page.facts.waiting} games you haven't started` + (page.facts.waitingHours ? `. The ones Ember has times for would take about ${page.facts.waitingHours}.` : ".")
                    }
                }
                Column {
                    Layout.preferredWidth: Math.min(Theme.px(620), page.width * 0.36)
                    Layout.alignment: Qt.AlignTop
                    spacing: Theme.px(6)
                    Txt { text: "Most played"; size: 26; font.weight: Font.Bold; bottomPadding: Theme.px(8) }
                    Repeater {
                        id: top
                        model: page.all.top
                        Btn {
                            id: entry
                            required property var modelData
                            width: parent.width
                            quiet: true
                            text: modelData.name
                            padding: Theme.px(7); leftPadding: Theme.px(8)
                            checked: page.chosen === modelData.key
                            onClicked: {
                                page.chosen = checked ? "" : modelData.key
                                forceActiveFocus(Qt.MouseFocusReason)
                            }
                            contentItem: Row {
                                spacing: Theme.px(16)
                                Image { id: small; width: Theme.px(36); height: Theme.px(54); asynchronous: true; source: Theme.picture(entry.modelData.cover, width * Screen.devicePixelRatio, height * Screen.devicePixelRatio, Theme.px(5) * Screen.devicePixelRatio)
                                    Rectangle { anchors.fill: parent; z: -1; radius: Theme.px(5); color: Theme.cinder } }
                                Column {
                                    anchors.verticalCenter: parent.verticalCenter
                                    width: parent.width - small.width - parent.spacing
                                    spacing: Theme.px(8)
                                    RowLayout {
                                        width: parent.width
                                        Txt { text: entry.modelData.name; size: 18; font.weight: Font.DemiBold; Layout.fillWidth: true }
                                        Txt { text: entry.modelData.text; size: 16; color: Theme.muted }
                                    }
                                    Rectangle { width: Math.max(height, parent.width * entry.modelData.share); height: Theme.px(6); radius: height / 2; color: entry.checked ? Theme.flame : Theme.ember }
                                }
                            }
                            background: Rectangle { radius: Theme.radius; color: entry.lit || entry.checked ? Theme.cinder : "transparent"; border { width: entry.visualFocus ? Theme.px(3) : 0; color: Theme.flame } }
                        }
                    }
                    Txt { visible: top.count === 0; text: "Your launchers haven't recorded any play time yet."; color: Theme.muted; width: parent.width; wrapMode: Text.Wrap }
                }
            }

            Column {
                width: parent.width
                spacing: Theme.px(16)
                Txt { text: "Screenshots"; size: 26; font.weight: Font.Bold }
                Txt { visible: page.pictures?.length === 0; text: "None yet. Press F12 while playing a Steam game to take one."; color: Theme.muted }
                Flow {
                    id: wall
                    readonly property int columns: Math.max(2, Math.floor(width / Theme.px(380)))
                    width: parent.width
                    spacing: Theme.gap
                    Repeater {
                        id: shots
                        model: page.pictures?.slice(0, 120) ?? []
                        Btn {
                            id: shot
                            required property var modelData
                            required property int index
                            width: Math.floor((wall.width - (wall.columns - 1) * wall.spacing) / wall.columns)
                            height: Math.round(width * 9 / 16)
                            padding: 0; leftPadding: 0
                            text: `${modelData.name}, ${modelData.when}`
                            onClicked: page.opened = index
                            contentItem: Image { asynchronous: true; source: Theme.picture(shot.modelData.code, shot.width * Screen.devicePixelRatio, shot.height * Screen.devicePixelRatio, Theme.radius * Screen.devicePixelRatio) }
                            background: Rectangle { radius: Theme.radius; color: Theme.ash }
                            Rectangle {
                                anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
                                height: Theme.px(48); radius: Theme.radius
                                visible: shot.lit
                                color: Qt.alpha(Theme.coal, 0.85)
                                Txt { anchors { fill: parent; leftMargin: Theme.px(14); rightMargin: Theme.px(14) } text: shot.modelData.name + "     " + shot.modelData.when; size: 15; verticalAlignment: Text.AlignVCenter }
                            }
                            Rectangle { anchors { fill: parent; margins: -Theme.px(3) } radius: Theme.radius + Theme.px(3); color: "transparent"; border { width: Theme.px(3); color: Theme.flame } visible: shot.lit }
                        }
                    }
                }
            }
        }
    }
    Scroll { id: wheel; view: scroll; enabled: page.opened < 0 }

    Rectangle {     // one screenshot, full size
        id: viewer
        readonly property var shot: page.opened >= 0 ? page.pictures?.[page.opened] : null
        property bool padArea: true
        anchors.fill: parent
        z: 5
        visible: shot !== null
        color: Qt.alpha(Theme.coal, 0.97)
        onVisibleChanged: if (visible) next.forceActiveFocus(Qt.TabFocusReason)
        Keys.onLeftPressed: page.step(-1)
        Keys.onRightPressed: page.step(1)
        Keys.onUpPressed: (event) => event.accepted = true
        MouseArea { anchors.fill: parent; onClicked: page.goBack() }
        Image {
            anchors { fill: parent; topMargin: Theme.px(104); bottomMargin: Theme.px(96); leftMargin: Theme.px(60); rightMargin: Theme.px(60) }
            fillMode: Image.PreserveAspectFit
            asynchronous: true
            source: viewer.shot ? Theme.picture(viewer.shot.code, width * Screen.devicePixelRatio, height * Screen.devicePixelRatio, 0, "fit") : ""
        }
        Row {
            anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: Theme.px(26) }
            spacing: Theme.px(10)
            Btn { text: "Previous"; onClicked: page.step(-1) }
            Btn { id: next; text: "Next"; onClicked: page.step(1) }
            Txt { text: viewer.shot ? `${viewer.shot.name}     ${viewer.shot.when}` : ""; size: 17; leftPadding: Theme.px(16); rightPadding: Theme.px(16); anchors.verticalCenter: parent.verticalCenter }
            Btn { text: "Open its folder"; onClicked: ember.extras.openPictureFolder(viewer.shot.code) }
            Btn { text: "Close"; onClicked: page.goBack() }
        }
    }
}
