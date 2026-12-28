import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "."

// What's downloading, what can be updated, and how full your drives are.
FocusScope {
    id: page
    property bool padArea: true
    property var space: ({ drives: [], games: [] })
    readonly property var list: ember.downloads
    readonly property bool signedIn: list.accounts.some(store => store.account)
    signal up()
    signal stores()
    signal details(string key)
    signal remove(string key)
    Keys.onUpPressed: if (!ember.pad.go("up")) up()
    function takeFocus() { first.forceActiveFocus(Qt.TabFocusReason) }
    function measure() { if (visible) space = list.space() }
    onVisibleChanged: measure()
    Connections { target: ember; function onLibraryChanged() { page.measure() } }

    Flickable {
        id: scroll
        anchors { fill: parent; topMargin: Theme.px(108); bottomMargin: Theme.px(24) }
        contentHeight: Math.max(queue.height, drives.height) + Theme.px(60)
        clip: true
        interactive: false
        boundsBehavior: Flickable.StopAtBounds

        Column {
            id: queue
            anchors { left: parent.left; leftMargin: Theme.margin; right: drives.left; rightMargin: Theme.px(56) }
            topPadding: Theme.px(16)
            spacing: Theme.px(18)

            RowLayout {
                width: parent.width
                spacing: Theme.px(10)
                Txt { text: "Downloads"; size: 34; font.weight: Font.Bold; Layout.fillWidth: true }
                Btn { visible: page.list.items.some(item => item.state === "done" || item.state === "failed"); text: "Clear finished"; onClicked: page.list.tidy() }
                Btn { id: first; text: "Check for updates"; enabled: !page.list.busy; onClicked: page.list.checkUpdates() }
            }
            Txt { text: page.list.busy; visible: text; color: Theme.flame; width: parent.width; wrapMode: Text.Wrap }

            Repeater {
                model: page.list.items
                Rectangle {
                    id: item
                    required property var modelData
                    readonly property bool working: modelData.state === "working"
                    readonly property bool bad: modelData.state === "failed"
                    width: queue.width
                    height: body.height + Theme.px(36)
                    radius: Theme.px(16)
                    color: Theme.ash
                    Column {
                        id: body
                        anchors { left: parent.left; right: parent.right; top: parent.top; margins: Theme.px(18); leftMargin: Theme.px(24) }
                        spacing: Theme.px(12)
                        RowLayout {
                            width: parent.width
                            spacing: Theme.px(8)
                            Column {
                                Layout.fillWidth: true
                                spacing: Theme.px(3)
                                Txt { text: item.modelData.name; size: item.working ? 24 : 20; font.weight: Font.Bold; width: parent.width }
                                Txt { text: (item.modelData.update ? "Update     " : "") + item.modelData.words; size: 16; color: item.bad ? Theme.flame : Theme.muted; width: parent.width; wrapMode: Text.Wrap }
                            }
                            Btn { visible: item.modelData.state === "waiting" && page.list.active > 1; text: "Do this next"; onClicked: page.list.first(item.modelData.key) }
                            Btn { visible: ["waiting", "working"].includes(item.modelData.state); text: "Pause"; onClicked: page.list.pause(item.modelData.key) }
                            Btn { visible: ["paused", "failed"].includes(item.modelData.state); text: item.bad ? "Try again" : "Carry on"; onClicked: page.list.resume(item.modelData.key) }
                            Btn { visible: item.modelData.state === "done"; main: true; text: "Play"; onClicked: ember.play(item.modelData.key) }
                            Btn { visible: item.modelData.state !== "done"; quiet: true; text: "Remove"; onClicked: page.list.remove(item.modelData.key) }
                        }
                        RowLayout {
                            visible: item.working || (item.modelData.state === "paused" && item.modelData.percent > 0)
                            width: parent.width
                            spacing: Theme.px(16)
                            Rectangle {
                                Layout.fillWidth: true; Layout.preferredHeight: Theme.px(10)
                                radius: height / 2; color: Theme.cinder
                                Rectangle {
                                    width: Math.max(height, parent.width * item.modelData.percent / 100); height: parent.height; radius: height / 2
                                    gradient: Gradient { orientation: Gradient.Horizontal; GradientStop { position: 0; color: Theme.hot } GradientStop { position: 1; color: Theme.bright } }
                                }
                            }
                            Txt { text: `${Math.floor(item.modelData.percent)}%`; size: 18; font.weight: Font.Bold }
                        }
                    }
                }
            }
            Column {
                visible: page.list.items.length === 0
                width: parent.width
                topPadding: Theme.px(8); bottomPadding: Theme.px(8)
                spacing: Theme.px(16)
                Txt { text: page.signedIn ? "Nothing is downloading" : "Install Epic, GOG and Amazon games from here"; size: 22; font.weight: Font.DemiBold }
                Txt {
                    width: parent.width; wrapMode: Text.Wrap; color: Theme.muted; lineHeight: 1.3
                    text: page.signedIn ? "Games you own but haven't installed are in your Library. Choose one, then press Install."
                                        : "Sign in to a store and every game you own there appears in your Library, ready to install."
                }
                Btn { visible: !page.signedIn; main: true; text: "Choose a store"; onClicked: page.stores() }
            }

            Item { width: 1; height: Theme.px(4); visible: updates.count > 0 }
            RowLayout {
                visible: updates.count > 0
                width: parent.width
                Txt { text: "Updates"; size: 26; font.weight: Font.Bold; Layout.fillWidth: true }
                Btn { visible: updates.count > 1; text: "Update all"; onClicked: page.list.updates.forEach(game => page.list.update(game.key)) }
            }
            Repeater {
                id: updates
                model: page.list.updates
                RowLayout {
                    required property var modelData
                    width: queue.width
                    Txt { text: parent.modelData.name; size: 19; Layout.fillWidth: true }
                    Btn { text: "Update"; onClicked: page.list.update(parent.modelData.key) }
                }
            }
        }

        Column {
            id: drives
            anchors { right: parent.right; rightMargin: Theme.margin }
            width: Math.min(Theme.px(560), page.width * 0.34)
            topPadding: Theme.px(22)
            spacing: Theme.px(16)
            Txt { text: "Space on your drives"; size: 26; font.weight: Font.Bold }
            Repeater {
                model: page.space.drives
                Column {
                    id: drive
                    required property var modelData
                    width: drives.width
                    spacing: Theme.px(8)
                    RowLayout {
                        width: parent.width
                        Txt { text: drive.modelData.name; size: 18; font.weight: Font.DemiBold; Layout.fillWidth: true }
                        Txt { text: `${drive.modelData.free} free of ${drive.modelData.total}`; size: 16; color: Theme.muted }
                    }
                    Rectangle {
                        width: parent.width; height: Theme.px(10); radius: height / 2; color: Theme.cinder
                        Rectangle { width: parent.width * drive.modelData.full; height: parent.height; radius: height / 2; color: drive.modelData.full > 0.9 ? "#ff5a3c" : Theme.flame }
                    }
                }
            }
            Txt { text: "Biggest games"; size: 22; font.weight: Font.Bold; topPadding: Theme.px(16); visible: biggest.count > 0 }
            Repeater {
                id: biggest
                model: page.space.games
                RowLayout {
                    id: big
                    required property var modelData
                    width: drives.width
                    spacing: Theme.px(10)
                    Btn {
                        Layout.fillWidth: true
                        quiet: true
                        text: big.modelData.name
                        padding: Theme.px(8); leftPadding: Theme.px(10)
                        onClicked: page.details(big.modelData.key)
                        contentItem: Column {
                            spacing: Theme.px(6)
                            RowLayout {
                                width: parent.width
                                Txt { text: big.modelData.name; size: 17; Layout.fillWidth: true }
                                Txt { text: big.modelData.size; size: 16; color: Theme.muted }
                            }
                            Rectangle { width: parent.width * big.modelData.share; height: Theme.px(4); radius: height / 2; color: Theme.hover }
                        }
                        background: Rectangle { radius: Theme.radius; color: parent.lit ? Theme.cinder : "transparent"; border { width: parent.visualFocus ? Theme.px(3) : 0; color: Theme.flame } }
                    }
                    Btn { visible: big.modelData.ours; text: "Remove"; size: 16; padding: Theme.px(8); onClicked: page.remove(big.modelData.key) }
                }
            }
        }
    }
    Scroll { id: wheel; view: scroll }
    function look(push) { wheel.push(push) }
}
