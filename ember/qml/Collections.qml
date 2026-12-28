import QtQuick
import "."

// Puts a game in your own collections, or takes it out.
Sheet {
    id: sheet
    property var game: ({ key: "", name: "" })
    property var groups: []         // the collections this game is in
    title: "Collections"
    help: `Choose where ${game.name} belongs. A collection with no games in it disappears.`
    function show(chosen) { game = chosen; groups = chosen.groups; name.text = ""; open() }
    function set(group, on) {
        ember.setGroup(game.key, group, on)
        groups = on ? [...groups, group] : groups.filter(other => other !== group)
    }

    Flow {
        width: parent.width
        spacing: Theme.px(10)
        Repeater {
            model: ["Favourites", ...ember.collections.map(group => group.name).filter(name => !["Favourites", "Hidden"].includes(name))]
            Btn {
                required property string modelData
                readonly property bool inside: sheet.groups.includes(modelData)
                text: inside ? `✓  ${modelData}` : modelData
                checked: inside
                onClicked: sheet.set(modelData, !inside)
            }
        }
    }
    Row {
        spacing: Theme.px(10)
        Field { id: name; width: Theme.px(340); maximumLength: 40; placeholderText: "Name a new collection"; Accessible.name: placeholderText; onAccepted: make.click() }
        Btn { id: make; text: "Make it"; enabled: !["", "hidden"].includes(name.text.trim().toLowerCase()); height: name.height; onClicked: { sheet.set(name.text.trim(), true); name.clear() } }
    }
}
