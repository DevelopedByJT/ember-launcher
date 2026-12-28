import QtQuick
import QtQuick.Dialogs
import QtQuick.Layouts
import "."

// Options for one Windows game. The Advanced part stays folded away until you want it.
Sheet {
    id: sheet
    property string key
    property bool advanced: false
    readonly property var game: ember.windows.games[key] ?? ({ name: "", options: [], folder: "", proton: "", fps: 0, arguments: "" })
    signal fix(string key)
    wide: 860
    title: game.name
    function show(chosen) { key = chosen; advanced = false; words.text = game.arguments; frames.text = game.fps || ""; open() }

    component Switchy: Toggle {     // a toggle for this game instead of for Ember
        property bool on
        setting: ""
        onOnChanged: checked = on
    }

    SettingRow {
        width: parent.width
        title: "Proton version"
        detail: "Proton is what lets Windows games run on Linux. If a game misbehaves, try another version. The usual one is chosen in Settings."
        Pick { model: ember.windows.versions.map((v, i) => i ? v : { path: "", name: "The usual one" }); current: sheet.game.proton; onChosen: (path) => ember.windows.set(sheet.key, "proton", path) }
    }
    SettingRow {
        width: parent.width
        title: "Show frames per second"
        detail: ember.windows.hasOverlay ? "Puts a small MangoHud display in the corner." : "Needs MangoHud. In a terminal:  sudo apt install mangohud"
        Switchy { on: sheet.game.overlay ?? false; enabled: ember.windows.hasOverlay; opacity: enabled ? 1 : 0.4; onToggled: ember.windows.set(sheet.key, "overlay", checked); Accessible.name: parent.title }
    }
    SettingRow {
        width: parent.width
        title: "GameMode"
        detail: ember.windows.hasGameMode ? "Gives the game more of your processor while it runs." : "Needs GameMode. In a terminal:  sudo apt install gamemode"
        Switchy { on: sheet.game.gamemode ?? false; enabled: ember.windows.hasGameMode; opacity: enabled ? 1 : 0.4; onToggled: ember.windows.set(sheet.key, "gamemode", checked); Accessible.name: parent.title }
    }
    Flow {
        width: parent.width
        spacing: Theme.px(10)
        Btn { text: "Fix this game"; onClicked: { sheet.close(); sheet.fix(sheet.key) } }
        Btn { text: "Open its Windows folder"; onClicked: ember.windows.openFolder(sheet.key) }
        Btn { text: sheet.advanced ? "Hide advanced" : "Advanced"; checked: sheet.advanced; onClicked: sheet.advanced = !sheet.advanced }
    }

    Column {
        visible: sheet.advanced
        width: parent.width
        spacing: Theme.px(24)
        SettingRow {
            width: parent.width
            title: "Limit frames per second"
            detail: "Leave empty for no limit."
            Field { id: frames; Layout.preferredWidth: Theme.px(120); maximumLength: 3; validator: IntValidator { bottom: 0; top: 500 } onEditingFinished: ember.windows.set(sheet.key, "fps", parseInt(text) || 0); Accessible.name: parent.title }
        }
        SettingRow {
            width: parent.width
            title: "Launch options"
            detail: "Extra words passed to the game, such as -windowed."
            Field { id: words; Layout.preferredWidth: Theme.px(330); maximumLength: 500; onEditingFinished: ember.windows.set(sheet.key, "arguments", text); Accessible.name: parent.title }
        }
        Repeater {
            model: ember.windows.options
            SettingRow {
                required property var modelData
                width: parent.width
                title: modelData.title
                detail: modelData.detail
                Switchy { on: sheet.game.options.includes(parent.modelData.id); onToggled: ember.windows.option(sheet.key, parent.modelData.id, checked); Accessible.name: parent.title }
            }
        }
        component Group: Column {
            property string title
            property string detail
            property alias buttons: flow.data
            width: parent.width
            spacing: Theme.px(12)
            Column {
                width: parent.width
                spacing: Theme.px(4)
                Txt { text: parent.parent.title; size: 19; font.weight: Font.DemiBold }
                Txt { text: parent.parent.detail; size: 16; color: Theme.muted; width: parent.width; wrapMode: Text.Wrap }
            }
            Flow { id: flow; width: parent.width; spacing: Theme.px(8) }
        }
        Group {
            title: "Install a missing Windows part"
            detail: "Only if a game asks for one, or Fix this game suggests it."
            buttons: Repeater {
                model: ember.windows.addOns
                Btn { required property var modelData; text: modelData.title; size: 16; padding: Theme.px(9); onClicked: { ember.windows.addOn(sheet.key, modelData.id); sheet.close() } }
            }
        }
        Group {
            title: "Tools"
            detail: "These open inside this game's own Windows folder, so other games aren't affected."
            buttons: [
                Repeater {
                    model: ember.windows.tools
                    Btn { required property var modelData; text: modelData.title; size: 16; padding: Theme.px(9); onClicked: { ember.windows.tool(sheet.key, modelData.id); sheet.close() } }
                },
                Btn { text: "Run a patch or mod installer…"; size: 16; padding: Theme.px(9); onClicked: patch.open() },
                Btn { text: "Change which file starts the game…"; size: 16; padding: Theme.px(9); onClicked: { ember.windows.findPrograms(sheet.key); sheet.close() } }
            ]
        }
    }
    FileDialog {
        id: patch
        title: "Choose a file to run"
        nameFilters: ["Windows programs (*.exe *.EXE *.msi *.MSI)"]
        onAccepted: { ember.windows.runFile(sheet.key, selectedFile); sheet.close() }
    }
}
