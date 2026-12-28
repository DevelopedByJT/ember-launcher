import QtQuick

// Hold the middle mouse button and move the mouse to scroll, like a web browser. The further
// you move from where you pressed, the faster it goes. Nothing is drawn on the screen.
DragHandler {
    id: hold
    signal moved(real views)        // how far to go this frame, counted in screenfuls
    readonly property real pull: (centroid.position.y - centroid.pressPosition.y) / Theme.px(100)
    acceptedButtons: Qt.MiddleButton
    acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
    target: null
    dragThreshold: 6
    property FrameAnimation clock: FrameAnimation {
        running: hold.active
        onTriggered: {
            const far = Math.max(0, Math.abs(hold.pull) - 0.12)       // a small still spot around where you pressed
            if (far) hold.moved(Math.sign(hold.pull) * (0.6 * far + 1.1 * far * far) * Math.min(0.05, frameTime))
        }
    }
}
