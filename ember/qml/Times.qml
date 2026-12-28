import QtQuick
import "."

// Times to beat, side by side. Hidden when there are none.
Row {
    id: times
    required property var game
    spacing: Theme.px(28)
    visible: list.count > 0
    Repeater {
        id: list
        model: (times.game?.times ?? []).filter(time => time.value)
        Column {
            required property var modelData
            spacing: Theme.px(2)
            Txt { text: parent.modelData.value; size: 21; font.weight: Font.Bold }
            Txt { text: parent.modelData.label; size: 14; color: Theme.muted }
        }
    }
}
