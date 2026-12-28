import QtQuick
import "."

// The big row on Home. The chosen game grows wide while the last one shrinks.
//
// Both sizes and the scroll position follow one number, "progress", so they always
// move together. That's what keeps the game you clicked still under your mouse,
// even when the last chosen game is far out of sight.
FocusScope {
    id: row
    property string title
    property alias model: cards.model
    readonly property int count: cards.count
    property int current: -1
    property int last: -1
    property real progress: 1
    property int moved: 0       // goes up when the list is re-sorted
    readonly property var game: { moved; return current >= 0 && current < count ? cards.itemAt(current)?.game ?? null : null }
    readonly property real chosenCentre: strip.x + place(current) - strip.contentX + wideWidth / 2

    readonly property int tall: Theme.px(264)
    readonly property int coverWidth: Math.round(tall * 2 / 3)
    readonly property int wideWidth: Math.round(tall * 460 / 215)
    readonly property int step: coverWidth + Theme.gap
    readonly property int extra: wideWidth - coverWidth
    signal menu(var game)

    height: heading.height + Theme.px(16) + tall
    visible: count > 0

    function growth(i) { return i === current ? progress : i === last ? 1 - progress : 0 }
    function place(i) { return i * step + extra * ((current >= 0 && i > current ? progress : 0) + (last >= 0 && i > last ? 1 - progress : 0)) }

    function pick(index) {
        row.forceActiveFocus()
        if (index === current || index < 0 || index >= count) return
        slide.stop()
        strip.cancelFlick()
        progress = 1
        const onScreen = place(index) - strip.contentX      // where you clicked it
        last = current
        current = index
        progress = 0
        slide.start = strip.contentX
        // Keep it exactly there, unless its wide version wouldn't fit.
        const stay = Theme.limit(onScreen, 0, Math.max(0, strip.width - wideWidth - Theme.margin))
        slide.end = Theme.limit(index * step - stay, 0, Math.max(0, strip.contentWidth - strip.width))
        slide.restart()
    }
    function backToStart() {
        slide.stop()
        last = -1
        progress = 1
        current = count ? 0 : -1
        strip.contentX = 0
        moved++
    }
    NumberAnimation {
        id: slide
        property real start: 0
        property real end: 0
        target: row
        property: "progress"
        from: 0; to: 1
        duration: Theme.still ? 1 : 220
        easing.type: Easing.OutCubic
    }
    onProgressChanged: if (slide.running) strip.contentX = slide.start + (slide.end - slide.start) * progress

    Txt { id: heading; x: Theme.margin; text: row.title; size: 26; font.weight: Font.Bold }
    Flickable {
        id: strip
        anchors { top: heading.bottom; topMargin: Theme.px(16) }
        x: Theme.margin
        width: parent.width - x
        height: row.tall
        contentWidth: row.count * row.step + row.extra + Theme.margin
        flickableDirection: Flickable.HorizontalFlick
        Repeater {
            id: cards
            Card {
                required property int index
                x: row.place(index)
                z: index === row.current ? 1 : 0
                tall: row.tall
                grow: row.growth(index)
                selected: index === row.current
                TapHandler {
                    acceptedButtons: Qt.LeftButton
                    onTapped: row.pick(index)
                    onDoubleTapped: ember.play(game.key)
                }
                TapHandler {
                    acceptedButtons: Qt.RightButton
                    onTapped: { row.pick(index); row.menu(game) }
                }
            }
        }
    }
    Keys.onLeftPressed: pick(current - 1)
    Keys.onRightPressed: pick(current + 1)
    Keys.onReturnPressed: if (game) ember.play(game.key)
    Keys.onEnterPressed: if (game) ember.play(game.key)
    Keys.onMenuPressed: if (game) menu(game)
    Component.onCompleted: backToStart()
    Connections {
        target: cards.model
        function onModelReset() { Qt.callLater(row.backToStart) }
        function onLayoutChanged() { Qt.callLater(row.backToStart) }
        function onRowsInserted() { Qt.callLater(row.backToStart) }
        function onRowsRemoved() { Qt.callLater(row.backToStart) }
    }
}
