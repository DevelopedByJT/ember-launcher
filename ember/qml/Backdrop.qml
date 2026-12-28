import QtQuick
import "."

// The big background picture. Fades from one game to the next.
Item {
    id: backdrop
    property var game: null
    property bool soften: false     // darker, for pages with a lot of text on top
    property bool useSecond: false
    // Rounded up so resizing the window doesn't redraw the picture every pixel.
    readonly property int drawWidth: Math.ceil(width * Screen.devicePixelRatio / 160) * 160
    readonly property int drawHeight: Math.ceil(height * Screen.devicePixelRatio / 90) * 90
    readonly property string wanted: !game || !visible ? "" : game.hero ? Theme.picture(game.hero, drawWidth, drawHeight)
                                                          : Theme.picture(game.cover, drawWidth / 2, drawHeight / 2, 0, "blur")
    onWantedChanged: settle.restart()
    clip: true

    Timer {     // wait a moment, so holding an arrow key doesn't load every picture
        id: settle
        interval: 90
        onTriggered: {
            const next = backdrop.useSecond ? first : second
            if (next.source == backdrop.wanted) backdrop.useSecond = !backdrop.useSecond
            else next.source = backdrop.wanted
        }
    }
    component Layer: Image {
        required property bool second
        anchors.fill: parent
        fillMode: Image.PreserveAspectCrop
        asynchronous: true
        opacity: backdrop.useSecond === second ? 1 : 0
        visible: opacity > 0
        onStatusChanged: if (source == backdrop.wanted && status !== Image.Loading) backdrop.useSecond = second
        Behavior on opacity { NumberAnimation { duration: Theme.still ? 0 : 350 } }
    }
    Layer { id: first; second: false }
    Layer { id: second; second: true }

    Rectangle {     // shade on the left, so white text is always readable
        anchors.fill: parent
        visible: backdrop.wanted !== ""
        gradient: Gradient {
            orientation: Gradient.Horizontal
            GradientStop { position: 0; color: Qt.alpha(Theme.coal, backdrop.soften ? 0.9 : 0.8) }
            GradientStop { position: 0.32; color: Qt.alpha(Theme.coal, backdrop.soften ? 0.7 : 0.35) }
            GradientStop { position: 0.6; color: Qt.alpha(Theme.coal, backdrop.soften ? 0.5 : 0) }
        }
    }
    Rectangle {     // and at the top and bottom, to blend into the page
        anchors.fill: parent
        visible: backdrop.wanted !== ""
        gradient: Gradient {
            GradientStop { position: 0; color: Qt.alpha(Theme.coal, backdrop.soften ? 0.6 : 0.35) }
            GradientStop { position: 0.2; color: Qt.alpha(Theme.coal, 0) }
            GradientStop { position: 0.6; color: Qt.alpha(Theme.coal, 0) }
            GradientStop { position: 1; color: Qt.alpha(Theme.coal, backdrop.soften ? 0.95 : 0.5) }
        }
    }
}
