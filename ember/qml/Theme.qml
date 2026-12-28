pragma Singleton
import QtQuick

// Every colour, size and speed in one place. Change a value here and the whole app follows.
QtObject {
    property real scale: 1
    property bool still: false
    property string name: "ember"

    // Page, panels, outlines, buttons, hovered, text, quieter text, accent, lighter accent, links,
    // the two ends of the Play button, and the words on it.
    readonly property var shades: ({
        ember:  ["#1c1310", "#2c1f1a", "#44302a", "#3b2a23", "#57403a", "#f8eee7", "#c9b3a7", "#ff7a1a", "#ffb347", "#8ccaff", "#ff6a1f", "#ffae3d", "#2a1206"],
        ash:    ["#141414", "#212121", "#363636", "#2c2c2c", "#484848", "#f4f2f0", "#b6b1ad", "#ff7a1a", "#ffb347", "#8ccaff", "#ff6a1f", "#ffae3d", "#2a1206"],
        frost:  ["#0e1620", "#18232f", "#2b3b4c", "#223140", "#3b5066", "#eef5fb", "#a8bccd", "#2f9bff", "#8fd3ff", "#ffcb8a", "#3f9dff", "#86d0ff", "#06192c"],
        moss:   ["#101711", "#1b261d", "#30412f", "#273527", "#425841", "#eff6ec", "#adc0a9", "#5cb85a", "#b5e07c", "#8ccaff", "#58b95a", "#b3df74", "#0c1f0c"],
        violet: ["#17111f", "#251c31", "#3d2f50", "#322641", "#53416b", "#f5effb", "#bcaecd", "#a45cff", "#e0a6ff", "#ffcb8a", "#a968ff", "#e29cff", "#1f0a33"],
    })[name]
    readonly property color coal: shades[0]
    readonly property color ash: shades[1]
    readonly property color cinder: shades[2]
    readonly property color button: shades[3]
    readonly property color hover: shades[4]
    readonly property color text: shades[5]
    readonly property color muted: shades[6]
    readonly property color ember: shades[7]
    readonly property color flame: shades[8]
    readonly property color link: shades[9]
    readonly property color hot: shades[10]
    readonly property color bright: shades[11]
    readonly property color onBright: shades[12]

    readonly property int gap: px(14)
    readonly property int margin: px(48)
    readonly property int radius: px(10)
    readonly property int speed: still ? 0 : 180

    function limit(value, low, high) { return Math.max(low, Math.min(high, value)) }
    function px(size) { return Math.max(1, Math.round(size * scale)) }

    // Address of a picture drawn at an exact size (see art.py).
    function picture(code, width, height, corner, mode) {
        return code ? `image://art/${mode || "card"}/${Math.round(width)}x${Math.round(height)}x${Math.round(corner || 0)}/${code}` : ""
    }
}
