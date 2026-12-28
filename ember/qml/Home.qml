import QtQuick
import QtQuick.Effects
import "."

FocusScope {
    property bool padArea: true
    id: home
    readonly property var game: recent.game
    readonly property int cut: Math.round(height * 0.72)     // where the background picture ends
    readonly property int tabsAt: launchers.y - Theme.px(100)
    readonly property bool atTop: page.contentY < Theme.px(20)
    signal menu(var game)
    signal details(string key)
    signal addGame()
    signal setUpEmulators()
    signal pickOne()
    signal up()

    function takeFocus() { recent.forceActiveFocus() }

    Flickable {
        id: page
        anchors.fill: parent
        // Always tall enough to bring the launchers up to the top.
        contentHeight: Math.max(hub.y + hub.implicitHeight, home.tabsAt + height)
        interactive: false      // scrolled by the wheel, so dragging only ever moves the cards

        Backdrop { game: home.game; width: parent.width; height: home.cut }

        // The burn line: it glows brightest under the chosen game.
        Item {
            y: home.cut - height / 2
            width: parent.width
            height: Theme.px(150)
            clip: true
            visible: recent.visible
            Rectangle { anchors.centerIn: parent; width: parent.width; height: Theme.px(2); color: Theme.ember; opacity: 0.4 }
            Image {
                source: "../assets/glow.png"
                layer.enabled: Theme.ember != "#ff7a1a"      // the picture is orange, so other themes tint it
                layer.effect: MultiEffect { colorization: 1; colorizationColor: Theme.ember }
                width: Theme.px(2400)
                height: Theme.px(150)
                x: recent.chosenCentre - width / 2
            }
        }

        Column {
            anchors { left: parent.left; leftMargin: Theme.margin; bottom: recent.top; bottomMargin: Theme.px(26) }
            width: parent.width * 0.5
            spacing: Theme.px(16)
            visible: home.game !== null

            Txt { text: home.game?.name ?? ""; size: 46; font.weight: Font.Bold; width: parent.width; wrapMode: Text.Wrap; maximumLineCount: 2 }
            Row {
                spacing: Theme.px(22)
                Repeater {
                    model: home.game ? [home.game.storeName, home.game.played, home.game.playtime].filter(Boolean) : []
                    Txt { required property string modelData; text: modelData; size: 18; color: Theme.muted; font.weight: Font.Medium }
                }
            }
            Times { game: home.game }
            Row {
                spacing: Theme.px(12)
                Keys.onDownPressed: recent.forceActiveFocus()
                Keys.onUpPressed: home.up()
                Btn {
                    id: play
                    text: "Play"
                    main: true
                    size: 21
                    width: Theme.px(300)
                    onClicked: ember.play(home.game.key)
                    Keys.onRightPressed: choose.forceActiveFocus(Qt.TabFocusReason)
                }
                Btn {
                    id: choose
                    height: play.height
                    text: "Pick something for me"
                    onClicked: home.pickOne()
                    Keys.onLeftPressed: play.forceActiveFocus(Qt.TabFocusReason)
                }
            }
        }

        MainRow {
            id: recent
            focus: true
            width: parent.width
            y: home.cut - height + Theme.px(132)     // the cards sit half over the picture's edge
            title: anyPlayed ? "Recently played" : "Your games"
            model: ember.recent
            property bool anyPlayed: false      // the list is in order, so the first game tells us
            onMovedChanged: anyPlayed = (game?.last ?? 0) > 0
            onGameChanged: if (game) ember.selected(game.key)
            onMenu: (game) => home.menu(game)
            onActiveFocusChanged: if (activeFocus) scroll.moveTo(0)
            Keys.onUpPressed: play.forceActiveFocus(Qt.TabFocusReason)
            Keys.onDownPressed: apps.itemAt(0)?.forceActiveFocus(Qt.TabFocusReason)
        }

        Row {
            id: launchers
            anchors.horizontalCenter: parent.horizontalCenter
            y: recent.y + recent.height + Theme.px(36)
            spacing: Theme.px(34)
            Repeater {
                id: apps
                model: ember.launchers
                function chosen() { return itemAt(ember.launchers.indexOf(hub.name)) }
                Btn {
                    id: app
                    required property int index
                    required property string modelData
                    readonly property bool current: hub.name === modelData
                    quiet: true
                    text: modelData
                    padding: Theme.px(10)
                    background: Rectangle {
                        radius: Theme.radius
                        color: app.lit || (app.current && !home.atTop) ? Qt.alpha(Theme.cinder, 0.6) : "transparent"
                        border { width: app.visualFocus ? Theme.px(3) : 0; color: Theme.flame }
                    }
                    contentItem: Column {
                        spacing: Theme.px(6)
                        Image {
                            anchors.horizontalCenter: parent.horizontalCenter
                            source: `../assets/logos/${app.modelData.toLowerCase()}.png`
                            width: Theme.px(54); height: width
                            fillMode: Image.PreserveAspectFit
                            mipmap: true
                        }
                        Txt { anchors.horizontalCenter: parent.horizontalCenter; text: app.modelData; size: 16; font.weight: Font.DemiBold }
                    }
                    // Shows its section below, which has the button that opens the launcher.
                    onClicked: { ember.showHub(modelData); scroll.moveTo(home.tabsAt) }
                    Keys.onRightPressed: apps.itemAt(index + 1)?.forceActiveFocus(Qt.TabFocusReason)
                    Keys.onLeftPressed: apps.itemAt(index - 1)?.forceActiveFocus(Qt.TabFocusReason)
                    Keys.onUpPressed: recent.forceActiveFocus()
                    Keys.onDownPressed: hub.takeFocus()
                }
            }
        }

        Hub {
            id: hub
            y: launchers.y + launchers.height
            width: parent.width
            onMenu: (game) => home.menu(game)
            onDetails: (key) => home.details(key)
            onAddGame: home.addGame()
            onSetUpEmulators: home.setUpEmulators()
            onUp: apps.chosen()?.forceActiveFocus(Qt.TabFocusReason)
            onReveal: (y) => scroll.moveTo(hub.y + y - Theme.px(130))
        }
    }
    Scroll { id: scroll; view: page }
    function look(push) { scroll.push(push) }

    Column {
        anchors.centerIn: parent
        spacing: Theme.px(14)
        visible: !recent.visible
        Txt { anchors.horizontalCenter: parent.horizontalCenter; text: "No installed games found yet"; size: 28; font.weight: Font.Bold }
        Txt { anchors.horizontalCenter: parent.horizontalCenter; text: "Install a game in one of your launchers and it will appear here by itself."; color: Theme.muted }
    }
}
