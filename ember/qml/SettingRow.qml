import QtQuick
import QtQuick.Layouts
import "."

// A title and explanation on the left, with its control on the right.
RowLayout {
    property string title
    property string detail
    spacing: Theme.px(28)
    Layout.fillWidth: true
    Column {
        Layout.fillWidth: true
        spacing: Theme.px(4)
        Txt { text: parent.parent.title; size: 19; font.weight: Font.DemiBold; width: parent.width }
        Txt { text: parent.parent.detail; size: 16; color: Theme.muted; width: parent.width; wrapMode: Text.Wrap; lineHeight: 1.25; visible: text }
    }
}
