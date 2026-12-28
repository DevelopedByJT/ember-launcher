import QtQuick
import QtQuick.Effects
import "."

// One game picture. "grow" goes from 0 (cover) to 1 (the large wide card on Home).
Item {
    id: card
    required property var game
    property real grow: 0
    property bool selected: false
    property int tall: Theme.px(264)
    readonly property int coverWidth: Math.round(tall * 2 / 3)
    readonly property int wideWidth: Math.round(tall * 460 / 215)
    readonly property string wideArt: game.wide || game.hero
    readonly property real dim: game.installed ? 1 : 0.5
    readonly property real sharp: Screen.devicePixelRatio

    width: coverWidth + (wideWidth - coverWidth) * grow
    height: tall

    component Picture: Image {
        anchors.centerIn: parent
        height: card.height
        asynchronous: true
        visible: opacity > 0
    }

    RectangularShadow {     // the warm glow around the chosen game
        anchors.fill: parent
        radius: Theme.radius
        blur: Theme.px(46)
        spread: Theme.px(5)
        color: Theme.ember
        visible: opacity > 0
        opacity: card.selected ? 0.8 : 0
        Behavior on opacity { NumberAnimation { duration: Theme.speed } }
    }
    Rectangle {
        anchors.fill: parent
        radius: Theme.radius
        color: Theme.ash
    }
    Txt {       // shown when a game has no picture yet
        anchors { fill: parent; margins: Theme.px(14) }
        visible: !card.game.cover
        text: card.game.name
        opacity: card.dim
        size: 20
        font.weight: Font.Bold
        wrapMode: Text.Wrap
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
    }
    Item {
        anchors.fill: parent
        clip: true
        Picture {   // behind the cover: a soft backdrop, for games without wide artwork
            width: card.wideWidth
            opacity: card.wideArt ? 0 : card.grow * card.dim
            source: card.grow > 0 && !card.wideArt ? Theme.picture(card.game.cover, card.wideWidth, card.tall, Theme.radius, "blur") : ""
        }
        Picture {
            width: card.coverWidth
            opacity: (wide.status === Image.Ready ? 1 - card.grow : 1) * card.dim     // stays until the wide one is ready
            source: Theme.picture(card.game.cover, card.coverWidth * card.sharp, card.tall * card.sharp, Theme.radius * card.sharp)
        }
        Picture {
            id: wide
            width: card.wideWidth
            opacity: status === Image.Ready ? card.grow * card.dim : 0
            visible: true       // so it loads before it's seen
            source: card.grow > 0 ? Theme.picture(card.wideArt, card.wideWidth * card.sharp, card.tall * card.sharp, Theme.radius * card.sharp) : ""
        }
    }
    Rectangle {     // your favourites
        anchors { right: parent.right; top: parent.top; margins: Theme.px(9) }
        visible: (card.game.groups ?? []).includes("Favourites")
        width: Theme.px(30); height: width; radius: width / 2
        color: Qt.alpha(Theme.coal, 0.85)
        Txt { anchors.centerIn: parent; text: "♥"; size: 17; color: Theme.ember }
    }
    Badge { anchors { left: parent.left; top: parent.top; margins: Theme.px(9) } text: card.game.running ? "Playing" : "" }
    Rectangle {
        anchors { fill: parent; margins: -Theme.px(3) }
        radius: Theme.radius + Theme.px(3)
        color: "transparent"
        border { width: Theme.px(3); color: Theme.flame }
        visible: card.selected
    }
}
