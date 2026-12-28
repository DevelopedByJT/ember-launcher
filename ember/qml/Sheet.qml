import QtQuick
import QtQuick.Controls.Basic
import "."

// A window inside Ember, for forms and options. Scrolls if there's more than fits.
Popup {
    id: sheet
    property string title
    property string help
    property int wide: 720
    default property alias parts: body.data
    modal: true
    anchors.centerIn: Overlay.overlay
    width: Math.min(Theme.px(wide), window.width - Theme.px(60))
    height: Math.min(top.height + Theme.px(24) + body.implicitHeight + topPadding + bottomPadding, window.height - Theme.px(60))
    padding: Theme.px(32)
    background: Rectangle { color: Theme.ash; radius: Theme.px(16); border { width: 1; color: Theme.cinder } }
    Overlay.modal: Rectangle { color: "#b3100a08" }
    focus: true
    onOpened: {
        scroller.contentY = 0
        window.sheets++
        if (ember.pad.lastUsed) shut.nextItemInFocusChain().forceActiveFocus(Qt.TabFocusReason)    // the first choice, ready for A
    }
    onClosed: { window.sheets--; window.focusPage() }

    contentItem: FocusScope {
        property bool padArea: true     // arrow keys and controllers stay inside this window
        focus: true
        Keys.onUpPressed: ember.pad.go("up")
        Keys.onDownPressed: ember.pad.go("down")
        Keys.onLeftPressed: ember.pad.go("left")
        Keys.onRightPressed: ember.pad.go("right")
        Column {
            id: top
            width: parent.width - shut.width
            spacing: Theme.px(8)
            Txt { text: sheet.title; size: 27; font.weight: Font.Bold; width: parent.width }
            Txt { text: sheet.help; color: Theme.muted; width: parent.width; wrapMode: Text.Wrap; lineHeight: 1.3; visible: text }
        }
        Btn { id: shut; anchors.right: parent.right; text: "✕"; quiet: true; leftPadding: Theme.px(14); onClicked: sheet.close(); Accessible.name: "Close" }
        Flickable {
            id: scroller
            anchors { top: top.bottom; topMargin: Theme.px(24); left: parent.left; right: parent.right; bottom: parent.bottom }
            contentHeight: body.implicitHeight
            clip: contentHeight > height
            interactive: false
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar { policy: scroller.contentHeight > scroller.height + 2 ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff }
            Column {
                id: body
                width: parent.width - (scroller.contentHeight > scroller.height + 2 ? Theme.px(20) : 0)
                spacing: Theme.px(24)
            }
        }
        Scroll { view: scroller }
    }
}
