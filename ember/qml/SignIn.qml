import QtQuick
import "."

// Signing in to a store happens on its own website. You bring back a one-time code.
Sheet {
    id: sheet
    property var store: ({ id: "", name: "" })
    property bool opened_: false
    function ask(which) { store = which; opened_ = false; code.text = ""; open() }
    title: `Sign in to ${store.name}`
    help: "You sign in on the store's own website, so Ember never sees your password."

    Column {
        width: parent.width
        spacing: Theme.px(12)
        Txt { text: "1.  Open the sign-in page"; size: 19; font.weight: Font.DemiBold }
        Btn { text: sheet.opened_ ? "Open it again" : "Open it"; main: !sheet.opened_; enabled: !ember.downloads.busy; onClicked: { ember.downloads.openSignIn(sheet.store.id); sheet.opened_ = true } }
    }
    Column {
        width: parent.width
        spacing: Theme.px(12)
        Txt { text: `2.  ${{ epic: "Copy everything on the page you see next", gog: "Copy the address of the page you see next", amazon: "Copy the address of the page you see next" }[sheet.store.id] ?? ""}`; size: 19; font.weight: Font.DemiBold; width: parent.width; wrapMode: Text.Wrap }
        Txt {
            width: parent.width; wrapMode: Text.Wrap; color: Theme.muted; lineHeight: 1.3
            text: ({ epic: "After you sign in, Epic shows a page of code. Click it, press Ctrl+A, then Ctrl+C.",
                     gog: "After you sign in, GOG shows a nearly empty page. Click the address bar at the top of your browser, press Ctrl+A, then Ctrl+C.",
                     amazon: "After you sign in, Amazon shows its home page or an error. Either is fine. Click the address bar at the top of your browser, press Ctrl+A, then Ctrl+C." })[sheet.store.id] ?? ""
        }
    }
    Column {
        width: parent.width
        spacing: Theme.px(12)
        Txt { text: "3.  Paste it here"; size: 19; font.weight: Font.DemiBold }
        Row {
            width: parent.width
            spacing: Theme.px(10)
            Field { id: code; width: parent.width - paste.width - Theme.px(10); maximumLength: 4000; echoMode: TextInput.Password; Accessible.name: "Paste here"; onAccepted: done.click() }
            Btn { id: paste; text: "Paste"; height: code.height; onClicked: { code.clear(); code.paste() } }
        }
        Btn { id: done; main: true; text: "Sign in"; width: Theme.px(200); enabled: code.text !== "" && !ember.downloads.busy; onClicked: { ember.downloads.signIn(sheet.store.id, code.text); code.clear(); sheet.close() } }
    }
    Txt { text: ember.downloads.busy; visible: text; color: Theme.flame; width: parent.width; wrapMode: Text.Wrap }
    onClosed: code.clear()
}
