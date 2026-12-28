import QtQuick
import "."

// One game from a shop, with its picture, price and saving.
Item {
    id: card
    required property var item
    required property color accent
    property real shape: 215 / 460      // height of the picture compared to its width
    property bool chosen: false
    property bool faded: false
    readonly property bool lit: hover.hovered || chosen
    signal opened()

    height: frame.height + words.height + Theme.px(12)

    Rectangle {
        id: frame
        width: parent.width
        height: Math.round(width * card.shape)
        radius: Theme.radius
        color: Theme.ash
        Txt {   // until the picture arrives, or if there isn't one
            anchors { fill: parent; margins: Theme.px(12) }
            text: card.item.title
            size: 17; font.weight: Font.Bold
            wrapMode: Text.Wrap
            horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
            visible: picture.status !== Image.Ready
        }
        Image {
            id: picture
            anchors.fill: parent
            asynchronous: true
            source: Theme.picture(ember.hub.pictures[card.item.image], width * Screen.devicePixelRatio, height * Screen.devicePixelRatio, Theme.radius * Screen.devicePixelRatio)
            opacity: status === Image.Ready ? (card.faded ? 0.45 : 1) : 0
            Behavior on opacity { NumberAnimation { duration: Theme.speed } }
        }
        Badge { anchors { left: parent.left; bottom: parent.bottom; margins: Theme.px(10) } text: card.item.badge; accent: card.accent }
        Rectangle {
            anchors { fill: parent; margins: -Theme.px(3) }
            radius: Theme.radius + Theme.px(3)
            color: "transparent"
            border { width: Theme.px(3); color: card.accent }
            visible: card.lit
        }
    }
    Column {
        id: words
        anchors { top: frame.bottom; topMargin: Theme.px(10) }
        width: parent.width
        spacing: Theme.px(3)
        Txt { text: card.item.title; width: parent.width; size: 16; font.weight: Font.DemiBold }
        Row {
            spacing: Theme.px(8)
            height: Theme.px(20)
            Txt { text: card.item.note; size: 16; color: card.item.badge ? Theme.text : Theme.muted; font.weight: card.item.was ? Font.Bold : Font.Normal }
            Txt { text: card.item.was; size: 14; color: Theme.muted; font.strikeout: true; visible: text; anchors.verticalCenter: parent.verticalCenter }
        }
    }
    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
    TapHandler { onTapped: card.opened() }
    Accessible.role: Accessible.Button
    Accessible.name: `${item.title} ${item.badge} ${item.note}`
}
