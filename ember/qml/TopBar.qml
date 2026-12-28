import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "."

Rectangle {
    id: bar
    property int page: 0
    property bool fullScreen: false
    property bool padArea: true     // pressing up here stays here
    property alias search: field
    signal go(int page)
    signal minimise()
    signal quit()
    signal leave()      // the Down key: hand control back to the page

    height: Theme.px(64)
    radius: Theme.px(16)
    color: Qt.alpha(Theme.coal, 0.82)
    Keys.onDownPressed: leave()

    RowLayout {
        anchors { fill: parent; leftMargin: Theme.px(18); rightMargin: Theme.px(14) }
        spacing: Theme.px(6)

        Image {
            source: `../assets/logo/${Theme.name}-mark.svg`
            sourceSize: Qt.size(Theme.px(46) * Screen.devicePixelRatio, Theme.px(46) * Screen.devicePixelRatio)
            Layout.preferredWidth: Theme.px(46)
            Layout.preferredHeight: Theme.px(46)
        }
        Txt {
            text: "Ember"
            size: 23
            font.weight: Font.Bold
            Layout.leftMargin: Theme.px(8)
            Layout.rightMargin: Theme.px(22)
        }
        Repeater {
            id: tabs
            model: [{ name: "Home", page: 0 }, { name: "Library", page: 1 }, { name: "Achievements", page: 6 }, { name: "Activity", page: 5 }, { name: ember.downloads.active ? `Downloads  ${ember.downloads.active}` : "Downloads", page: 4 }, { name: "Settings", page: 2 }]
            Btn {
                required property int index
                required property var modelData
                text: modelData.name
                quiet: true
                checked: bar.page === modelData.page
                onClicked: bar.go(modelData.page)
                Keys.onRightPressed: (tabs.itemAt(index + 1) ?? field).forceActiveFocus(Qt.TabFocusReason)
                Keys.onLeftPressed: tabs.itemAt(index - 1)?.forceActiveFocus(Qt.TabFocusReason)
            }
        }
        TextField {
            id: field
            Layout.leftMargin: Theme.px(18)
            Layout.preferredWidth: Theme.px(260)
            Layout.preferredHeight: Theme.px(42)
            leftPadding: Theme.px(18)
            placeholderText: "Find a game"
            placeholderTextColor: Theme.muted
            color: Theme.text
            selectionColor: Theme.ember
            font.pixelSize: Theme.px(17)
            maximumLength: 100
            Accessible.name: "Find a game"
            background: Rectangle {
                radius: height / 2
                color: Theme.ash
                border { width: field.activeFocus ? Theme.px(3) : 1; color: field.activeFocus ? Theme.flame : Theme.cinder }
            }
        }
        Item { Layout.fillWidth: true }
        Txt {
            id: clock
            size: 17
            font.weight: Font.DemiBold
            rightPadding: Theme.px(8)
            Timer {
                interval: 5000; running: true; repeat: true; triggeredOnStart: true
                onTriggered: clock.text = Qt.formatTime(new Date(), "HH:mm")
            }
        }
        Btn { visible: bar.fullScreen; text: "–"; quiet: true; leftPadding: Theme.px(14); onClicked: bar.minimise(); Accessible.name: "Minimise" }
        Btn { visible: bar.fullScreen; text: "✕"; quiet: true; leftPadding: Theme.px(14); onClicked: bar.quit(); Accessible.name: "Close Ember" }
    }
    readonly property var order: [0, 1, 6, 5, 4, 2]    // the tabs from left to right
    function takeFocus() { tabs.itemAt(Math.max(0, order.indexOf(page))).forceActiveFocus(Qt.TabFocusReason) }
}
