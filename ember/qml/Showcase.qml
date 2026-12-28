import QtQuick
import "."

// Your games' artwork and a clock, for when nobody's playing. Any key or movement ends it (see idle.py).
Rectangle {
    id: show
    property var scenes: []
    property int place: 0
    property bool second: false
    readonly property var scene: scenes.length ? scenes[place % scenes.length] : null
    color: Theme.coal
    opacity: ember.idle.showing ? 1 : 0
    visible: opacity > 0
    Behavior on opacity { NumberAnimation { duration: Theme.still ? 0 : ember.idle.showing ? 900 : 200 } }
    Connections {
        target: ember.idle
        function onChanged() { if (ember.idle.showing) { show.scenes = ember.extras.scenes(); show.place = 0; show.load() } }
    }
    function load() {
        second = !second
        const next = second ? two : one
        next.source = scene ? Theme.picture(scene.hero, width * Screen.devicePixelRatio, height * Screen.devicePixelRatio) : ""
        if (!Theme.still) next.drift.restart()
    }
    Timer { interval: 10000; running: show.visible && show.scenes.length > 1; repeat: true; onTriggered: { show.place++; show.load() } }

    component Scene: Image {
        required property bool isSecond
        property alias drift: slow
        width: parent.width; height: parent.height
        fillMode: Image.PreserveAspectCrop
        asynchronous: true
        smooth: true
        opacity: show.second === isSecond && status === Image.Ready ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: Theme.still ? 0 : 1600 } }
        NumberAnimation on scale { id: slow; from: 1; to: 1.07; duration: 12000; running: false }
    }
    Scene { id: one; isSecond: false }
    Scene { id: two; isSecond: true }
    Rectangle {
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        height: parent.height * 0.45
        gradient: Gradient { GradientStop { position: 0; color: "transparent" } GradientStop { position: 1; color: Qt.alpha(Theme.coal, 0.9) } }
    }
    Column {
        anchors { left: parent.left; bottom: parent.bottom; margins: Theme.px(70) }
        Txt { id: clock; size: 110; font.weight: Font.Bold }
        Txt { text: show.scene?.name ?? ""; size: 26; font.weight: Font.Medium }
    }
    Timer { interval: 1000; running: show.visible; repeat: true; triggeredOnStart: true; onTriggered: clock.text = Qt.formatTime(new Date(), "HH:mm") }
}
