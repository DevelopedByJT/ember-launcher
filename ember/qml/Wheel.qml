import QtQuick

// Turns the mouse wheel into "next" and "previous", anywhere on the page.
// The Library speed counts from the first click: at 50% it takes two clicks to move one
// game, at 200% one click moves two. Spinning quickly skips ahead.
WheelHandler {
    id: wheel
    signal step(int by)
    property real turned: 0
    property real burst: 1
    property double lastTurn: 0
    acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
    orientation: Qt.Vertical
    target: null
    onWheel: (event) => {
        const now = Date.now(), delta = event.angleDelta.y
        if (now - lastTurn > 2500 || delta * turned < 0) turned = 0      // a fresh start, or the other way
        burst = now - lastTurn < 90 ? Math.min(3, burst + 0.25 * Math.abs(delta) / 120) : 1
        lastTurn = now
        turn(delta * burst * ember.settings.library_speed)
    }
    function turn(amount) {
        turned += amount
        const steps = Math.trunc(turned / 120 + Math.sign(turned) * 0.001)      // the extra forgives rounding
        turned -= steps * 120
        if (steps) step(-steps)
    }
    property Hold hold: Hold {
        parent: wheel.parent
        enabled: wheel.enabled
        onActiveChanged: wheel.turned = 0
        onMoved: (views) => wheel.turn(views * -360)      // about three games fit on the screen
    }
}
