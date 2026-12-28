import QtQuick
import "."

// A smaller row of games. Drag it sideways, or click a game to see its details.
FocusScope {
    id: row
    property string title
    property alias model: cards.model
    readonly property var game: cards.currentItem?.game ?? null
    signal menu(var game)
    signal opened(var game)

    height: heading.height + Theme.px(16) + cards.height
    visible: cards.count > 0

    Txt { id: heading; x: Theme.margin; text: row.title; size: 26; font.weight: Font.Bold }
    ListView {
        id: cards
        readonly property int tall: Theme.px(232)
        anchors { top: heading.bottom; topMargin: Theme.px(16) }
        x: Theme.margin
        width: parent.width - x
        height: tall
        rightMargin: Theme.margin
        focus: true
        orientation: ListView.Horizontal
        spacing: Theme.gap
        cacheBuffer: Theme.px(800)
        highlightMoveDuration: Theme.speed
        delegate: Card {
            required property int index
            tall: cards.tall
            selected: ListView.isCurrentItem && row.activeFocus
            z: selected ? 1 : 0
            TapHandler {
                acceptedButtons: Qt.LeftButton
                onTapped: { cards.currentIndex = index; row.opened(game) }
            }
            TapHandler {
                acceptedButtons: Qt.RightButton
                onTapped: { cards.currentIndex = index; row.menu(game) }
            }
        }
        Keys.onReturnPressed: row.opened(row.game)
        Keys.onEnterPressed: row.opened(row.game)
        Keys.onMenuPressed: row.menu(row.game)
    }
}
