import QtQuick
import QtQuick.Dialogs
import QtQuick.Layouts
import "."

// Adds one of your own Windows games: a program that's ready to run, or an installer.
Item {
    id: root
    property var file: ({})         // what Ember makes of the file you chose
    property string finishing: ""   // the game whose installer has just closed
    property var programs: []

    function start() { file = {}; name.text = ""; form.open() }

    Sheet {
        id: form
        title: "Add a Windows game"
        help: "Choose the game's .exe file if it's ready to play, or its installer if it isn't. Ember works out which is which."
        Btn { text: root.file.path ? "Choose a different file" : "Choose a file…"; main: !root.file.path; onClicked: chooser.open() }
        Txt { visible: text; width: parent.width; wrapMode: Text.Wrap; color: Theme.flame; text: root.file.problem ?? "" }
        Column {
            visible: !!root.file.path
            width: parent.width
            spacing: Theme.px(20)
            Column {
                width: parent.width
                spacing: Theme.px(4)
                Txt { text: root.file.setup ? "This looks like an installer" : "This looks ready to play"; size: 19; font.weight: Font.DemiBold }
                Txt { text: root.file.path ?? ""; size: 15; color: Theme.muted; width: parent.width; elide: Text.ElideMiddle }
            }
            Column {
                width: parent.width
                spacing: Theme.px(6)
                Txt { text: "Name"; size: 16; font.weight: Font.DemiBold }
                Field { id: name; width: parent.width; Accessible.name: "Name"; onAccepted: add.click() }
                Txt { text: "Use the game's proper name, so Ember can find its artwork and details."; size: 15; color: Theme.muted }
            }
            Txt {
                width: parent.width; wrapMode: Text.Wrap; size: 15; color: Theme.muted; lineHeight: 1.3
                text: "Only add games you trust. Windows games can read your own files, just like any other program."
            }
            Btn {
                id: add
                main: true
                text: root.file.setup ? "Run the installer" : "Add to Ember"
                enabled: name.text.trim() !== ""
                onClicked: { ember.windows.add(name.text, root.file.path); form.close() }
            }
        }
    }
    FileDialog {
        id: chooser
        title: "Choose a Windows game or installer"
        nameFilters: ["Windows programs (*.exe *.EXE *.msi *.MSI *.bat)"]
        onAccepted: {
            root.file = ember.windows.guess(selectedFile)
            name.text = root.file.name ?? ""
            name.forceActiveFocus()
        }
    }

    // After an installer closes: which of these is the game?
    Sheet {
        id: which
        title: "Which one starts the game?"
        help: root.programs.length ? "These are the programs the installer left behind. The game is usually the first one."
                                   : "Ember couldn't find a game yet. If the installer is still going, let it finish. If it failed, run it again."
        Column {
            width: parent.width
            spacing: Theme.px(8)
            Repeater {
                model: root.programs
                Btn {
                    id: choice
                    required property var modelData
                    width: parent.width
                    text: modelData.name
                    onClicked: { ember.windows.useProgram(root.finishing, modelData.path); which.close() }
                    background: Rectangle { radius: Theme.radius; color: choice.lit ? Theme.cinder : Theme.coal; border { width: choice.visualFocus ? Theme.px(3) : 0; color: Theme.flame } }
                    contentItem: Column {
                        Txt { text: choice.modelData.name; size: 18; font.weight: Font.DemiBold; width: parent.width }
                        Txt { text: choice.modelData.folder; size: 14; color: Theme.muted; width: parent.width; elide: Text.ElideMiddle }
                    }
                }
            }
        }
        Row {
            spacing: Theme.px(10)
            Btn { text: "Choose it myself…"; onClicked: itself.open() }
            Btn { text: "Run the installer again"; onClicked: { ember.windows.installAgain(root.finishing); which.close() } }
        }
    }
    FileDialog {
        id: itself
        title: "Choose the program that starts the game"
        nameFilters: ["Windows programs (*.exe *.EXE *.bat)"]
        currentFolder: ember.windows.games[root.finishing] ? `file://${encodeURI(ember.windows.games[root.finishing].folder)}` : ""
        onAccepted: { ember.windows.useFile(root.finishing, selectedFile); which.close() }
    }
    Connections {
        target: ember.windows
        function onFound(key, programs) { root.finishing = key; root.programs = programs; which.open() }
    }
}
