import QtQuick
import "."

// Mouse wheel scrolling for every page. One click of the wheel moves about three
// quarters of the view, and spinning quickly goes faster still. Settings > Display
// has one speed for pages and another for the Library.
WheelHandler {
    id: wheel
    required property Flickable view
    property real goal: 0
    property real burst: 1          // grows while you keep spinning
    property double lastTurn: 0
    property real speed: 0.75 * ember.settings.page_speed       // how much of the view one click moves
    readonly property real top: view.originY - view.topMargin
    readonly property real bottom: Math.max(top, view.originY + view.contentHeight + view.bottomMargin - view.height)

    function moveTo(y) {
        goal = Theme.limit(y, top, bottom)
        glide.restart()
    }
    function push(amount) { glide.stop(); view.contentY = Theme.limit(view.contentY + amount * Theme.px(26), top, bottom) }   // controller
    acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
    orientation: Qt.Vertical
    target: null
    enabled: bottom > top
    onWheel: (event) => {
        // Some mice also report tiny pixel steps. Only a touchpad's are worth following.
        const turned = event.angleDelta.y, fingers = event.pixelDelta.y
        if (fingers && (event.device?.type === PointerDevice.TouchPad || event.phase > 0)) {
            glide.stop()
            view.contentY = Theme.limit(view.contentY - fingers * 3 * speed, top, bottom)
            return
        }
        const now = Date.now(), from = glide.running ? goal : view.contentY
        const spinning = now - lastTurn < 130 && turned * (from - view.contentY) <= 0
        burst = spinning ? Math.min(3, burst + 0.3) : 1
        lastTurn = now
        moveTo(from - turned / 120 * view.height * speed * burst)
    }
    property Hold hold: Hold {
        parent: wheel.parent
        enabled: wheel.enabled
        onActiveChanged: wheel.glide.stop()
        onMoved: (views) => wheel.view.contentY = Theme.limit(wheel.view.contentY + views * wheel.view.height, wheel.top, wheel.bottom)
    }
    property NumberAnimation glide: NumberAnimation {
        target: wheel.view
        property: "contentY"
        to: wheel.goal
        duration: Theme.still ? 0 : 200
        easing.type: Easing.OutCubic
    }
}
