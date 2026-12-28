import QtQuick
import "."

// Asks for API keys. Saved keys are never shown again, only replaced.
Sheet {
    id: dialog
    property string website
    property var fields: []     // [{ name, label }]
    wide: 620
    onOpened: boxes.itemAt(0).input.forceActiveFocus()

    function askSteamGridDB() {
        ask({ title: "SteamGridDB key", website: "https://www.steamgriddb.com/profile/preferences/api",
              help: "Sign in on SteamGridDB, make a key on the page that opens, and paste it here.",
              fields: [{ name: "steamgriddb_api_key", label: "Key" }] })
    }
    function ask(options) { Object.assign(dialog, options); open() }
    function save() {
        const values = {}
        for (let i = 0; i < boxes.count; i++) values[fields[i].name] = boxes.itemAt(i).input.text
        ember.saveKeys(values)
        close()
    }
    Repeater {
        id: boxes
        model: dialog.visible ? dialog.fields : []      // so nothing typed is kept after closing
        Column {
            required property var modelData
            property alias input: input
            width: parent.width
            spacing: Theme.px(6)
            Txt { text: parent.modelData.label; size: 16; font.weight: Font.DemiBold }
            Field {
                id: input
                width: parent.width
                echoMode: TextInput.Password
                placeholderText: ember.savedKeys.includes(parent.modelData.name) ? "Saved. Type here to replace it" : ""
                Accessible.name: parent.modelData.label
                onAccepted: dialog.save()
            }
        }
    }
    Row {
        spacing: Theme.px(10)
        Btn { text: "Save"; main: true; width: Theme.px(150); onClicked: dialog.save() }
        Btn { text: "Get a key"; onClicked: Qt.openUrlExternally(dialog.website) }
        Btn { text: "Cancel"; quiet: true; onClicked: dialog.close() }
    }
}
