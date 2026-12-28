import QtQuick
import "."

// Explains, then sets up, SteamGridDB's one-click website button.
Sheet {
    id: popup
    wide: 640
    title: "Send website pictures to Ember"
    Repeater {
        model: ["Press Set it up. SteamGridDB opens in your browser.",
                "On that page, turn on the big switch. You don't need to download SGDBoop: Ember does its job.",
                "From then on, open the website from a game's artwork page and press the button on any picture you like. If your browser asks, let it open Ember."]
        Row {
            required property string modelData
            required property int index
            spacing: Theme.px(14)
            Txt { text: parent.index + 1; size: 19; font.weight: Font.Bold; color: Theme.flame }
            Txt { text: parent.modelData; width: Theme.px(540); wrapMode: Text.Wrap; lineHeight: 1.3 }
        }
    }
    Txt {
        text: "If you use SGDBoop for Steam, its links will open Ember instead."
        size: 15; color: Theme.muted; width: parent.width; wrapMode: Text.Wrap
    }
    Row {
        spacing: Theme.px(10)
        Btn { text: "Set it up"; main: true; width: Theme.px(180); onClicked: { ember.picker.setUpWebsite(); popup.close() } }
        Btn { text: "Not now"; quiet: true; onClicked: popup.close() }
    }
}
