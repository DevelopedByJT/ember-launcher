import QtQuick
import QtQuick.Controls.Basic
import "."

// A box to type in.
TextField {
    id: field
    height: Theme.px(46)
    leftPadding: Theme.px(14)
    maximumLength: 200
    color: Theme.text
    selectionColor: Theme.ember
    selectByMouse: true
    font.pixelSize: Theme.px(17)
    placeholderTextColor: Theme.muted
    background: Rectangle { radius: Theme.radius; color: Theme.coal; border { width: field.activeFocus ? Theme.px(2) : 1; color: field.activeFocus ? Theme.flame : Theme.cinder } }
}
