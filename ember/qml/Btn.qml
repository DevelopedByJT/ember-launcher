import QtQuick
import QtQuick.Controls.Basic
import "."

Button {
    id: button
    property bool main: false     // the big gradient button
    property bool quiet: false    // no box until hovered
    property int align: Text.AlignHCenter
    property real size: 17
    readonly property bool lit: hovered || visualFocus

    focusPolicy: Qt.TabFocus
    padding: Theme.px(11)
    leftPadding: Theme.px(20)
    rightPadding: leftPadding
    opacity: enabled ? 1 : 0.45
    Accessible.name: text
    Keys.onReturnPressed: click()
    Keys.onEnterPressed: click()

    contentItem: Txt {
        text: button.text
        size: button.size
        font.weight: button.main || button.checked ? Font.Bold : Font.DemiBold
        color: button.main || button.checked ? Theme.onBright : Theme.text
        horizontalAlignment: button.align
        verticalAlignment: Text.AlignVCenter
    }
    background: Rectangle {
        radius: button.main ? Theme.radius : height / 2
        color: button.checked ? Theme.flame : button.lit ? Theme.hover : button.quiet ? "transparent" : Theme.button
        border.width: button.visualFocus ? Theme.px(3) : 0
        border.color: button.main || button.checked ? Theme.text : Theme.flame
        gradient: button.main ? fire : null
        Gradient {
            id: fire
            orientation: Gradient.Horizontal
            GradientStop { position: 0; color: button.lit ? Qt.lighter(Theme.hot, 1.12) : Theme.hot }
            GradientStop { position: 1; color: button.lit ? Qt.lighter(Theme.bright, 1.12) : Theme.bright }
        }
    }
    HoverHandler { cursorShape: Qt.PointingHandCursor }
}
