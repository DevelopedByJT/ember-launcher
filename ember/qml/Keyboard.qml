import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "."

// An on-screen keyboard for controllers. Press A on a text box to open it. It types straight
// into that box, and hides what you type if the box does.
Popup {
    id: keyboard
    property var box: null          // the text box being typed in
    property bool shift: false
    property bool symbols: false
    readonly property var rows: symbols ? ["1234567890", "!@#$%^&*()", "-_=+/\\:;'\"", "?.,<>[]{}~"]
                                        : ["1234567890", "qwertyuiop", "asdfghjkl'", "zxcvbnm-_."]
    function show(target) { box = target; shift = false; symbols = false; open() }
    function type(text) {
        if (box.selectedText) box.remove(box.selectionStart, box.selectionEnd)
        if (box.length < box.maximumLength) box.insert(box.cursorPosition, text)
        shift = false
    }
    function erase() { if (box.selectedText) box.remove(box.selectionStart, box.selectionEnd); else if (box.cursorPosition) box.remove(box.cursorPosition - 1, box.cursorPosition) }
    function finish() { const target = box; close(); target.accepted() }       // the same as pressing Enter

    parent: Overlay.overlay
    x: Math.round((parent.width - width) / 2)
    y: parent.height - height - Theme.px(28)
    z: 10
    width: Math.min(Theme.px(980), parent.width - Theme.px(40))
    padding: Theme.px(22)
    focus: true
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
    background: Rectangle { color: Theme.ash; radius: Theme.px(16); border { width: Theme.px(2); color: Theme.hover } }
    onOpened: keys.itemAt(1).children[0].forceActiveFocus(Qt.TabFocusReason)      // the letter Q
    onClosed: box?.forceActiveFocus(Qt.TabFocusReason)
    enter: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Theme.speed } }

    component KeyCap: Btn {
        size: 20
        leftPadding: 0
        Layout.fillWidth: true
        Layout.preferredWidth: 1
        implicitHeight: Theme.px(56)
        background: Rectangle { radius: Theme.radius; color: parent.checked ? Theme.flame : parent.lit ? Theme.hover : Theme.button; border { width: parent.visualFocus ? Theme.px(3) : 0; color: parent.checked ? Theme.text : Theme.flame } }
    }

    contentItem: FocusScope {
        property bool padArea: true
        focus: true
        implicitHeight: board.implicitHeight
        Keys.onPressed: (event) => {
            const ways = { [Qt.Key_Up]: "up", [Qt.Key_Down]: "down", [Qt.Key_Left]: "left", [Qt.Key_Right]: "right" }
            event.accepted = true
            if (event.key in ways) ember.pad.go(ways[event.key])
            else if (event.key === Qt.Key_Backspace) keyboard.erase()
            else if (event.text.length === 1 && event.text >= " ") keyboard.type(event.text)      // a real keyboard works too
            else event.accepted = false
        }
        ColumnLayout {
            id: board
            width: parent.width
            spacing: Theme.px(10)
            Rectangle {
                Layout.fillWidth: true
                implicitHeight: Theme.px(54)
                radius: Theme.radius
                color: Theme.coal
                Txt {
                    anchors { fill: parent; leftMargin: Theme.px(18); rightMargin: Theme.px(18) }
                    verticalAlignment: Text.AlignVCenter
                    elide: Text.ElideLeft       // the end of what you're typing always shows
                    size: 21
                    readonly property string typed: keyboard.box?.displayText ?? ""
                    text: typed ? typed.slice(0, keyboard.box.cursorPosition) + "|" + typed.slice(keyboard.box.cursorPosition) : keyboard.box?.placeholderText || keyboard.box?.Accessible.name || ""
                    color: typed ? Theme.text : Theme.muted
                }
            }
            Repeater {
                id: keys
                model: 4
                RowLayout {
                    required property int index
                    readonly property string letters: keyboard.rows[index]
                    Layout.fillWidth: true
                    spacing: Theme.px(8)
                    Repeater {
                        model: 10
                        KeyCap { required property int index; text: keyboard.shift ? parent.letters[index].toUpperCase() : parent.letters[index]; onClicked: keyboard.type(text) }
                    }
                }
            }
            RowLayout {
                Layout.fillWidth: true
                spacing: Theme.px(8)
                KeyCap { text: "Shift"; size: 17; Layout.preferredWidth: 1.6; checked: keyboard.shift; enabled: !keyboard.symbols; onClicked: keyboard.shift = !keyboard.shift }
                KeyCap { text: keyboard.symbols ? "Letters" : "Symbols"; size: 17; Layout.preferredWidth: 1.6; onClicked: keyboard.symbols = !keyboard.symbols }
                KeyCap { text: "Space"; size: 17; Layout.preferredWidth: 3; onClicked: keyboard.type(" ") }
                KeyCap { text: "Paste"; size: 17; Layout.preferredWidth: 1.3; onClicked: keyboard.box.paste() }
                KeyCap { text: "Delete"; size: 17; Layout.preferredWidth: 1.4; onClicked: keyboard.erase() }
                Btn { text: "Done"; size: 18; main: true; leftPadding: 0; Layout.fillWidth: true; Layout.preferredWidth: 1.8; implicitHeight: Theme.px(56); onClicked: keyboard.finish() }
            }
            Txt { text: "A: press a key     X: delete     LB: shift     RB: symbols     B: close"; size: 15; color: Theme.muted; Layout.alignment: Qt.AlignHCenter }
        }
    }
}
