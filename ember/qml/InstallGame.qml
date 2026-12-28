import QtQuick
import QtQuick.Dialogs
import QtQuick.Layouts
import "."

// "Install this?" for games you own at Epic, GOG and Amazon, and "Remove this?" afterwards.
Item {
    id: root
    property var game: ({ key: "", name: "", storeName: "", store: "" })
    property var size: null
    property var space: ({ free: "", freeBytes: 0 })
    signal queue()
    signal stores()

    function ask(key) {
        if (ember.downloads.items.some(item => item.key === key && !["done", "failed"].includes(item.state))) { queue(); return }
        game = ember.details(key)
        size = null
        space = ember.downloads.space()
        const signedIn = ember.downloads.accounts.some(store => store.id === game.store && store.account)
        if (!signedIn) { window.say(`Sign in to ${game.storeName} first`); stores(); return }
        install.open()
        ember.downloads.look(key)
    }
    function askRemove(key) { game = ember.details(key); remove.open() }

    Sheet {
        id: install
        title: `Install ${root.game.name}`
        help: `From ${root.game.storeName}. It downloads in the background, so you can carry on using Ember.`
        SettingRow {
            width: parent.width
            title: "Size"
            detail: !root.size ? "Asking the store…" : root.size.problem || (root.size.disk ? `${root.size.disk} on your drive${root.size.download && root.size.download !== root.size.disk ? `, ${root.size.download} to download` : ""}` : "The store didn't say")
        }
        SettingRow {
            width: parent.width
            title: "Where"
            detail: `${ember.settings.windows_folder || ember.windows.defaultFolder}\n${root.space.free} free`
            Btn { text: "Change"; onClicked: folder.open() }
        }
        Txt { visible: (root.size?.bytes ?? 0) > root.space.freeBytes; width: parent.width; wrapMode: Text.Wrap; color: Theme.flame; text: "There isn't enough room there. Choose another drive, or remove a game you've finished with." }
        Btn { main: true; text: "Install"; width: Theme.px(220); enabled: (root.size?.bytes ?? 0) <= root.space.freeBytes; onClicked: { ember.downloads.install(root.game.key); install.close(); window.say(`${root.game.name} is in your downloads`) } }
    }
    FolderDialog { id: folder; title: "Choose where games go"; onAccepted: { ember.setWindowsFolder(selectedFolder); root.space = ember.downloads.space() } }

    Sheet {
        id: remove
        title: root.game.shared ? `Hand ${root.game.name} back to Heroic?` : `Remove ${root.game.name}?`
        help: root.game.shared ? "Nothing is deleted. It starts through Heroic again, with the saves Heroic had. Saves you've made in Ember since then stay with Ember."
              : `This deletes ${root.game.size || "the game"} from your drive. You still own it, and can install it again.\nIts Windows folder is kept, because that's where most saved games are.`
        Row {
            spacing: Theme.px(10)
            Btn { text: "Keep it"; width: Theme.px(160); onClicked: remove.close() }     // first, so A can't delete by accident
            Btn { text: root.game.shared ? "Hand it back" : "Remove it"; main: true; width: Theme.px(200); onClicked: { ember.downloads.uninstall(root.game.key); remove.close() } }
        }
    }
    Connections {
        target: ember.downloads
        function onAskInstall(key) { root.ask(key) }
        function onSized(key, found) { if (key === root.game.key) root.size = found }
    }
}
