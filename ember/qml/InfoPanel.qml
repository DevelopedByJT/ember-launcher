import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "."

// Everything about the chosen game. Used by both Library views.
//
// Every game gets the same rows in the same places, with a dash for anything unknown,
// so the box never changes size as you move around. Only More opens it up.
Rectangle {
    id: panel
    property var game: null
    property bool tall: false       // Grid view: picture on top. List view: cover art on the left.
    readonly property int inside: Theme.px(26)
    readonly property real sharp: Screen.devicePixelRatio
    // List view: the same for every game, until More opens the full description.
    readonly property int snugHeight: 2 * inside + 2 + Math.max(cover.tall + Theme.px(16) + button.height, details.height)
    signal play()
    signal options()

    radius: Theme.px(16)
    color: Qt.alpha(Theme.coal, 0.88)
    border { width: 1; color: Theme.cinder }
    visible: game !== null
    onGameChanged: if (game?.key !== more.shownFor) { more.open = false; more.shownFor = game?.key ?? ""; scroll.contentY = 0 }

    Rectangle {     // always there in Grid view, so nothing below it moves
        id: banner
        visible: panel.tall
        width: parent.width
        height: visible ? Math.round(width * 0.24) : 0
        radius: panel.radius
        color: Theme.ash
        Image {
            readonly property string wide: panel.game?.wide || panel.game?.hero || ""
            anchors.fill: parent
            asynchronous: true
            source: panel.tall && panel.game ? Theme.picture(wide || panel.game.cover, width * panel.sharp, height * panel.sharp, panel.radius * panel.sharp, wide ? "card" : "blur") : ""
        }
    }
    Card {
        id: cover
        visible: !panel.tall && panel.game !== null
        game: panel.game ?? ({ name: "", cover: "", hero: "", wide: "", installed: true })
        anchors { left: parent.left; top: parent.top; margins: panel.inside }
        tall: visible ? Theme.px(318) : 0
    }
    Flickable {
        id: scroll
        anchors {
            top: banner.bottom; bottom: panel.tall ? button.top : parent.bottom
            left: panel.tall ? parent.left : cover.right; right: parent.right
            margins: panel.inside
        }
        contentHeight: details.height
        clip: true
        flickableDirection: Flickable.AutoFlickIfNeeded
        boundsBehavior: Flickable.StopAtBounds
        interactive: false
        ScrollBar.vertical: ScrollBar { policy: scroll.contentHeight > scroll.height + 2 ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff }

        Column {
            id: details
            width: parent.width - Theme.px(14)
            spacing: Theme.px(16)

            Column {
                width: parent.width
                spacing: Theme.px(8)
                Txt {
                    text: panel.game?.name ?? ""
                    size: panel.tall ? 32 : 28
                    font.weight: Font.Bold
                    width: parent.width
                    height: Theme.px(panel.tall ? 40 : 35)
                    fontSizeMode: Text.HorizontalFit    // long names get smaller instead of wrapping
                    minimumPixelSize: Theme.px(19)
                    verticalAlignment: Text.AlignVCenter
                }
                Row {
                    spacing: Theme.px(18)
                    Txt { id: store; text: panel.game?.storeName ?? ""; size: 16; color: Theme.muted; font.weight: Font.Medium }
                    Txt { text: panel.game?.genres ?? ""; size: 16; color: Theme.muted; font.weight: Font.Medium; width: details.width - store.width - parent.spacing }
                }
            }
            Column {
                width: parent.width
                spacing: Theme.px(6)
                Txt {
                    id: summary
                    text: panel.game?.summary || (!panel.game?.looked && ember.settings.online_info ? "Looking for a description…" : "No description found.")
                    size: 17
                    lineHeight: 1.35
                    width: parent.width
                    height: more.open ? whole.implicitHeight : shortHeight
                    wrapMode: Text.Wrap
                    maximumLineCount: more.open ? 200 : lines
                    readonly property int lines: 4
                    readonly property int shortHeight: Math.ceil(lines * oneLine.height * lineHeight) + 4
                    FontMetrics { id: oneLine; font: summary.font }
                    Txt { id: whole; visible: false; width: parent.width; text: parent.text; size: parent.size; lineHeight: parent.lineHeight; wrapMode: Text.Wrap }     // measures the full text
                }
                Btn {
                    id: more
                    property bool open: false
                    property string shownFor: ""
                    opacity: whole.implicitHeight > summary.shortHeight ? 1 : 0      // keeps its space when it isn't needed
                    enabled: opacity > 0
                    text: open ? "Less" : "More"
                    padding: 0; leftPadding: 0
                    contentItem: Txt { text: more.text; color: Theme.link; font.weight: Font.DemiBold; font.underline: more.lit }
                    background: null
                    onClicked: open = !open
                }
            }
            Column {
                width: parent.width
                spacing: Theme.px(10)
                Item {
                    width: parent.width
                    height: heading.height
                    Txt { id: heading; text: "How long to beat"; size: 18; font.weight: Font.Bold }
                    Txt {       // a rough guide: your playtime against the main story
                        readonly property real done: (panel.game?.minutes ?? 0) * 60 / Math.max(1, panel.game?.story ?? 0)
                        readonly property int hoursLeft: Math.max(1, Math.round(((panel.game?.story ?? 0) - (panel.game?.minutes ?? 0) * 60) / 3600))
                        anchors { right: parent.right; baseline: heading.baseline }
                        visible: (panel.game?.minutes ?? 0) > 0 && (panel.game?.story ?? 0) > 0
                        text: done < 0.97 ? `About ${hoursLeft} hour${hoursLeft === 1 ? "" : "s"} to go` : "Past the usual time for the main story"
                        size: 16
                        color: Theme.flame
                    }
                }
                RowLayout {
                    width: parent.width
                    spacing: Theme.px(10)
                    uniformCellSizes: true
                    Repeater {
                        id: times
                        model: panel.game?.times ?? []
                        Rectangle {
                            required property var modelData
                            Layout.fillWidth: true
                            implicitHeight: Theme.px(64)
                            radius: Theme.radius
                            color: Theme.ash
                            Column {
                                anchors.centerIn: parent
                                spacing: Theme.px(3)
                                Txt { anchors.horizontalCenter: parent.horizontalCenter; text: modelData.value || "–"; size: 21; font.weight: Font.Bold; color: modelData.value ? Theme.flame : Theme.muted }
                                Txt { anchors.horizontalCenter: parent.horizontalCenter; text: modelData.label; size: 14; color: Theme.muted }
                            }
                        }
                    }
                }
            }
            GridLayout {
                columns: panel.tall ? 2 : 4
                columnSpacing: Theme.px(24)
                rowSpacing: Theme.px(6)
                Repeater {
                    // Pairs of label and value, always all of them.
                    model: {
                        const game = panel.game, played = (game?.played ?? "").replace("Played ", "").replace("Last played ", "")
                        return ["Last played", game?.last ? played.charAt(0).toUpperCase() + played.slice(1) : "Not yet", "Time played", (game?.playtime ?? "").replace(" played", ""),
                                "Achievements", game?.achievements,
                                "ProtonDB", game?.rating, "Size", game?.size, "Released", game?.year, "Developer", game?.developer, "Publisher", game?.publisher].map(text => text || "–")
                    }
                    Txt {
                        required property int index
                        required property string modelData
                        text: modelData
                        size: 16
                        color: index % 2 ? Theme.text : Theme.muted
                        Layout.preferredWidth: Theme.px(index % 2 === 0 ? 112 : panel.tall ? 280 : 150)
                    }
                }
            }
        }
    }
    Scroll { view: scroll; speed: 0.75 * ember.settings.library_speed }      // only while there's more text than fits
    Btn {
        id: button
        anchors { left: parent.left; bottom: parent.bottom; margins: panel.inside }
        width: panel.tall ? Math.min(parent.width - 2 * panel.inside, Theme.px(300)) : cover.width
        main: true
        size: 20
        text: panel.game?.running ? "Playing" : panel.game?.installed ? "Play" : panel.game?.store === "windows" ? "Finish setup" : "Install"
        enabled: !panel.game?.running
        onClicked: panel.play()
    }
    Btn {
        anchors { left: button.right; leftMargin: Theme.px(12); verticalCenter: button.verticalCenter }
        visible: !!panel.game?.ours && (panel.game.installed || panel.game.store === "windows") && panel.tall
        text: "Options"
        onClicked: panel.options()
    }
}
