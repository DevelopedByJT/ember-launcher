import QtQuick
import QtQuick.Dialogs
import QtQuick.Layouts
import "."

// How to set up one console, step by step. The steps come from emulators.py.
Sheet {
    id: sheet
    property string console_: ""
    property var steps: []
    signal games()
    title: "Set up console games"
    help: "Pick a console, then work down the list. Ember ticks off the steps it can check."
    wide: 940
    function show(name) {
        console_ = name || console_ || ember.emulators.consoles[0]?.id || "snes"
        look()
        open()
    }
    function look() { steps = ember.emulators.guide(console_) }
    function go(link) {
        if (link === "folder") folder.open()
        else if (link === "system") ember.emulators.openSystemFolder()
        else if (link === "library") games()
        else ember.hub.open(link)
    }
    Connections { target: ember.emulators; function onChanged() { if (sheet.visible) sheet.look() } }
    Connections { target: window; function onActiveChanged() { if (window.active && sheet.visible) ember.emulators.refresh() } }     // you're back from the app store

    Pick { model: ember.emulators.known; current: sheet.console_; onChosen: (path) => { sheet.console_ = path; sheet.look() } }
    Repeater {
        model: sheet.steps
        RowLayout {
            id: step
            required property var modelData
            required property int index
            width: parent.width
            spacing: Theme.px(18)
            Rectangle {
                Layout.alignment: Qt.AlignTop
                implicitWidth: Theme.px(38); implicitHeight: width; radius: width / 2
                color: step.modelData.done ? Theme.flame : Theme.cinder
                Txt { anchors.centerIn: parent; text: step.modelData.done ? "✓" : step.index + 1; size: 18; font.weight: Font.Bold; color: step.modelData.done ? Theme.onBright : Theme.text }
            }
            Column {
                Layout.fillWidth: true
                spacing: Theme.px(4)
                Txt { text: step.modelData.title; size: 19; font.weight: Font.DemiBold; width: parent.width }
                Txt { text: step.modelData.text; size: 16; color: Theme.muted; width: parent.width; wrapMode: Text.Wrap; lineHeight: 1.25 }
            }
            Btn { visible: text; text: step.modelData.button; onClicked: sheet.go(step.modelData.link) }
        }
    }
    Rectangle { width: parent.width; height: 1; color: Theme.cinder }
    Repeater {
        model: [["Do the games run inside Ember?", "Ember finds them, starts them and counts your play time. The emulator is a separate program that fills the screen. Close the game and you're back in Ember."],
                ["Where are my saves?", "The emulator keeps them, just like when you use it on its own. Ember doesn't touch them."],
                ["A game won't start?", "Open the emulator and start the game from there. If it doesn't work there either, the emulator will usually say what's missing."],
                ["Where do games come from?", "Copy them from discs and cartridges you own. Ember doesn't come with games or start-up files, and can't download them."]]
        SettingRow { required property var modelData; width: parent.width; title: modelData[0]; detail: modelData[1] }
    }
    FolderDialog { id: folder; title: "Choose the folder with these games"; onAccepted: ember.emulators.choose(sheet.console_, selectedFolder) }
}
