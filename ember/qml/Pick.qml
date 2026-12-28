import QtQuick
import QtQuick.Controls.Basic
import "."

// A drop-down list. "model" is [{ name, path }] and "current" is the chosen path.
ComboBox {
    id: pick
    property string current
    signal chosen(string path)
    textRole: "name"
    valueRole: "path"
    implicitWidth: Theme.px(330)
    implicitHeight: Theme.px(46)
    currentIndex: Math.max(0, (model ?? []).findIndex(entry => entry.path === current))
    onActivated: chosen(currentValue)
    // Closed, it only reacts to Enter, so moving past it never changes the choice.
    Keys.onUpPressed: (event) => { if (popup.visible) event.accepted = false; else ember.pad.go("up") }
    Keys.onDownPressed: (event) => { if (popup.visible) event.accepted = false; else ember.pad.go("down") }
    property bool ready_: false      // opens when Enter comes back up, because letting go of it closes an open list
    Keys.onReturnPressed: (event) => { if (popup.visible) event.accepted = false; else ready_ = true }
    Keys.onReleased: (event) => {
        event.accepted = ready_ && event.key === Qt.Key_Return
        if (event.accepted) popup.open()
        ready_ = false
    }
    contentItem: Txt { text: pick.displayText; leftPadding: Theme.px(16); verticalAlignment: Text.AlignVCenter }
    indicator: Txt { x: pick.width - width - Theme.px(16); height: pick.height; text: "▾"; color: Theme.muted; verticalAlignment: Text.AlignVCenter }
    background: Rectangle { radius: Theme.radius; color: pick.hovered ? Theme.cinder : Theme.coal; border { width: pick.visualFocus ? Theme.px(3) : 1; color: pick.visualFocus ? Theme.flame : Theme.cinder } }
    delegate: ItemDelegate {
        id: entry
        required property var modelData
        required property int index
        width: pick.width - Theme.px(12)
        height: Theme.px(42)
        highlighted: pick.highlightedIndex === index
        contentItem: Txt { text: entry.modelData.name; verticalAlignment: Text.AlignVCenter; font.weight: pick.currentIndex === entry.index ? Font.Bold : Font.Normal }
        background: Rectangle { radius: Theme.px(8); color: entry.highlighted ? Theme.cinder : "transparent" }
    }
    popup: Popup {
        y: pick.height + Theme.px(4)
        width: pick.width
        padding: Theme.px(6)
        height: Math.min(contentItem.implicitHeight + 2 * padding, Theme.px(360))
        contentItem: ListView { implicitHeight: contentHeight; clip: true; model: pick.delegateModel; currentIndex: pick.highlightedIndex }
        background: Rectangle { color: Theme.coal; radius: Theme.radius; border { width: 1; color: Theme.cinder } }
    }
}
