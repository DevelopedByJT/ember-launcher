import QtQuick
import "."

// All text goes through here. PlainText means a game's name or description
// can never be treated as code or load something from the internet.
Text {
    property real size: 17
    textFormat: Text.PlainText
    color: Theme.text
    font.pixelSize: Theme.px(size)
    elide: Text.ElideRight
}
