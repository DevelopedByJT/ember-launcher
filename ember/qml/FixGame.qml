import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "."

// "Fix this game": things to try, easiest first.
Sheet {
    id: sheet
    property string key
    property bool closedEarly: false
    property var report: ({ clues: [], log: "" })
    property bool reading: false
    readonly property var game: ember.windows.games[key] ?? ({ name: "", options: [], own: false, proton: "" })
    readonly property string proton: (ember.windows.versions.find(v => v.path === (game.proton || ember.settings.proton)) ?? { name: "" }).name.replace(" (recommended)", "")
    wide: 860
    title: closedEarly ? `${game.name} closed straight away` : `Fix ${game.name}`
    help: "Try one thing, see if the game works, then come back for the next. The easiest come first."
    function show(chosen, early) { key = chosen; closedEarly = early ?? false; reading = false; report = ember.windows.report(chosen); open() }
    function solve(fix) {
        close()
        if (fix === "opengl") { ember.windows.option(key, "opengl", true); ember.play(key) }
        else if (fix === "proton") ember.windows.tryAnotherProton(key)
        else ember.windows.addOn(key, fix)
    }

    Rectangle {
        visible: sheet.report.clues.length > 0
        width: parent.width
        height: visible ? likely.height + Theme.px(40) : 0
        radius: Theme.radius
        color: Theme.coal
        Column {
            id: likely
            x: Theme.px(22); y: Theme.px(20)
            width: parent.width - 2 * x
            spacing: Theme.px(14)
            Txt { text: "Ember read the log. This is the likely cause:"; size: 17; color: Theme.flame; font.weight: Font.DemiBold }
            Repeater {
                model: sheet.report.clues
                RowLayout {
                    required property var modelData
                    width: parent.width
                    spacing: Theme.px(20)
                    Txt { text: parent.modelData.text; size: 18; wrapMode: Text.Wrap; Layout.fillWidth: true }
                    Btn { visible: parent.modelData.fix !== ""; main: true; text: parent.modelData.fix === "opengl" ? "Turn it on and play" : parent.modelData.fix === "proton" ? "Try another" : "Install it"; onClicked: sheet.solve(parent.modelData.fix) }
                }
            }
        }
    }
    SettingRow {
        width: parent.width
        title: "Try a different Proton version"
        detail: `Now using: ${sheet.proton}. This moves to the next one and starts the game.`
        Btn { text: "Try the next one"; enabled: ember.windows.versions.length > 1; onClicked: sheet.solve("proton") }
    }
    SettingRow {
        width: parent.width
        title: "Install Visual C++"
        detail: "A Windows part that most games need. Safe to install even if it isn't the problem."
        Btn { text: "Install it"; onClicked: sheet.solve("vcrun2022") }
    }
    SettingRow {
        width: parent.width
        title: "Use the older graphics mode"
        detail: sheet.game.options.includes("opengl") ? "It's on. Turn it off if it didn't help, because it's slower." : "For a black screen, or a crash as soon as the game opens."
        Btn {
            readonly property bool on: sheet.game.options.includes("opengl")
            text: on ? "Turn it off" : "Turn it on and play"
            onClicked: on ? ember.windows.option(sheet.key, "opengl", false) : sheet.solve("opengl")
        }
    }
    SettingRow {
        width: parent.width
        title: "Start again with a fresh Windows folder"
        detail: sheet.game.own ? "Not possible here, because the game itself is installed inside that folder."
                               : "The old folder is renamed and kept, not deleted. Saved games may still be inside it."
        Btn { text: "Make a fresh one"; enabled: !sheet.game.own; onClicked: { ember.windows.freshStart(sheet.key); sheet.close() } }
    }
    Btn { text: sheet.reading ? "Hide what went wrong" : "What went wrong"; onClicked: sheet.reading = !sheet.reading }
    Rectangle {
        visible: sheet.reading
        width: parent.width
        height: visible ? Math.min(log.implicitHeight + Theme.px(32), Theme.px(420)) : 0
        radius: Theme.radius
        color: Theme.coal
        clip: true
        Flickable {
            id: scroller
            anchors { fill: parent; margins: Theme.px(16) }
            contentHeight: log.implicitHeight
            interactive: false
            onContentHeightChanged: contentY = Math.max(0, contentHeight - height)
            ScrollBar.vertical: ScrollBar { policy: scroller.contentHeight > scroller.height ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff }
            TextEdit {      // can be selected and copied, never changed
                id: log
                width: parent.width - Theme.px(20)
                readOnly: true
                selectByMouse: true
                textFormat: TextEdit.PlainText
                wrapMode: TextEdit.Wrap
                text: sheet.report.log
                color: Theme.muted
                selectionColor: Theme.ember
                font { family: "monospace"; pixelSize: Theme.px(14) }
            }
        }
        Scroll { view: scroller }
    }
}
