import QtQuick
import "."

// A small coloured label, such as -75% or Free now.
Rectangle {
    property alias text: words.text
    property color accent: Theme.flame
    width: words.implicitWidth + Theme.px(18)
    height: Theme.px(28)
    radius: Theme.px(7)
    color: accent
    visible: words.text !== ""
    Txt { id: words; anchors.centerIn: parent; size: 15; font.weight: Font.Bold; color: "#14100e" }
}
