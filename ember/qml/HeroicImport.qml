import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "."

// Choose which Heroic games Ember should run itself (see heroic.py).
Sheet {
    id: sheet
    property var chosen: []
    readonly property var rows: ember.heroic.rows
    readonly property var able: rows.filter(row => !row.problem).map(row => row.key)
    readonly property bool signInNeeded: rows.some(row => row.problem.startsWith("Sign in"))
    readonly property string working: ember.heroic.working
    onWorkingChanged: if (!working) close()      // so you can read how it went
    signal stores()
    title: "Bring in your Heroic games"
    help: "Ember uses the game files you already have, and takes its own copy of your saves. Heroic keeps everything it has now."
    wide: 860
    function show() { ember.heroic.refresh(); chosen = able; open() }
    onAbleChanged: chosen = chosen.filter(key => able.includes(key))
    function pick(key) { chosen = chosen.includes(key) ? chosen.filter(other => other !== key) : [...chosen, key] }

    Txt { visible: sheet.rows.length === 0; text: "Every Heroic game that can move is already here."; size: 19; width: parent.width; wrapMode: Text.Wrap }
    Row {
        visible: sheet.able.length > 1
        spacing: Theme.px(8)
        Btn { text: "Choose all"; checked: sheet.chosen.length === sheet.able.length; onClicked: sheet.chosen = sheet.able }
        Btn { text: "Choose none"; checked: sheet.chosen.length === 0; onClicked: sheet.chosen = [] }
    }
    Column {
        width: parent.width
        spacing: Theme.px(4)
        Repeater {
            model: sheet.rows
            Btn {
                id: entry
                required property var modelData
                readonly property bool picked: sheet.chosen.includes(modelData.key)
                width: parent.width
                enabled: !modelData.problem && !ember.heroic.working
                opacity: modelData.problem ? 0.6 : 1
                quiet: true
                padding: Theme.px(10); leftPadding: Theme.px(12)
                text: `${modelData.name}, ${picked ? "chosen" : "not chosen"}`
                onClicked: sheet.pick(modelData.key)
                contentItem: RowLayout {
                    spacing: Theme.px(16)
                    Rectangle {
                        implicitWidth: Theme.px(26); implicitHeight: width; radius: Theme.px(6)
                        color: entry.picked ? Theme.flame : "transparent"
                        border { width: entry.picked ? 0 : Theme.px(2); color: Theme.hover }
                        Txt { anchors.centerIn: parent; visible: entry.picked; text: "✓"; size: 17; font.weight: Font.Bold; color: Theme.onBright }
                    }
                    Column {
                        Layout.fillWidth: true
                        spacing: Theme.px(2)
                        Txt { text: entry.modelData.name; size: 18; font.weight: Font.DemiBold; width: parent.width }
                        Txt { text: entry.modelData.problem || [entry.modelData.store, entry.modelData.size].filter(Boolean).join("     "); size: 15; color: Theme.muted; width: parent.width; wrapMode: Text.Wrap }
                    }
                }
                background: Rectangle { radius: Theme.radius; color: entry.lit ? Theme.cinder : "transparent"; border { width: entry.visualFocus ? Theme.px(3) : 0; color: Theme.flame } }
            }
        }
    }
    Row {
        spacing: Theme.px(12)
        Btn {
            main: true
            leftPadding: Theme.px(28)
            visible: sheet.able.length > 0
            enabled: sheet.chosen.length > 0 && !ember.heroic.working
            text: ember.heroic.working || `Bring in ${sheet.chosen.length} game${sheet.chosen.length === 1 ? "" : "s"}`
            onClicked: ember.heroic.bring(sheet.chosen)
        }
        Btn { visible: sheet.signInNeeded; text: "Go to sign-in"; onClicked: sheet.stores() }
    }
}
