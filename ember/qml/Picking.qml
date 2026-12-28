import QtQuick
import "."

// Chooses a game when you can't.
Sheet {
    id: sheet
    property var game: null
    property string mood: ""
    property string length: ""
    property int turn: 0
    title: "Pick something for me"
    wide: 900
    function show() { another(); open() }
    function another() {
        const found = ember.extras.pick(mood, length)
        game = found.key ? found : null
        if (game) ember.selected(game.key)
    }

    component Options: Row {
        id: options
        property var choices
        property string chosen
        signal chose(string value)
        spacing: Theme.px(8)
        Repeater {
            model: options.choices
            Btn { required property var modelData; text: modelData[0]; checked: options.chosen === modelData[1]; onClicked: options.chose(modelData[1]) }
        }
    }
    Column {
        spacing: Theme.px(12)
        Options { choices: [["Anything", ""], ["Something new to me", "new"], ["Carry on with one", "carry on"]]; chosen: sheet.mood; onChose: (value) => { sheet.mood = value; sheet.another() } }
        Options { choices: [["Any length", ""], ["10 hours or less", "short"], ["A long one", "long"]]; chosen: sheet.length; onChose: (value) => { sheet.length = value; sheet.another() } }
    }
    Row {
        visible: sheet.game !== null
        spacing: Theme.px(32)
        width: parent.width
        Card { id: cover; tall: Theme.px(330); game: sheet.game ?? ({ name: "", cover: "", hero: "", wide: "", installed: true }) }
        Column {
            width: parent.width - cover.width - parent.spacing
            height: cover.height
            spacing: Theme.px(14)
            Txt { text: sheet.game?.name ?? ""; size: 30; font.weight: Font.Bold; width: parent.width; wrapMode: Text.Wrap; maximumLineCount: 2 }
            Txt { text: [sheet.game?.storeName, sheet.game?.last ? sheet.game.played : "", sheet.game?.playtime].filter(Boolean).join("     "); size: 16; color: Theme.muted; width: parent.width }
            Times { game: sheet.game }
            Txt { visible: text; text: sheet.game?.summary ?? ""; color: Theme.muted; size: 16; width: parent.width; wrapMode: Text.Wrap; lineHeight: 1.3; maximumLineCount: 3 }
        }
    }
    Txt { visible: sheet.game === null; text: "Nothing installed fits that. Try a different choice above."; size: 19; width: parent.width; wrapMode: Text.Wrap }
    Row {
        visible: sheet.game !== null
        spacing: Theme.px(12)
        Btn { main: true; text: "Play"; size: 20; width: Theme.px(220); onClicked: { sheet.close(); ember.play(sheet.game.key) } }
        Btn { text: "Something else"; onClicked: sheet.another() }
    }
}
