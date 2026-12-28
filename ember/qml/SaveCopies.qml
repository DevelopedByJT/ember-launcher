import QtQuick
import QtQuick.Layouts
import "."

// One game's saves: make a copy now, or put an older one back.
Sheet {
    id: sheet
    property var game: ({ key: "", name: "" })
    property var found: null
    property string sure: ""    // the copy you're being asked about
    readonly property var vault: ember.backups.state
    function show(chosen) { game = chosen; found = null; sure = ""; open(); ember.backups.look(chosen.key) }
    title: `Saves for ${game.name}`
    help: vault.ready ? "Ember keeps the last five copies. Putting one back always backs up your current saves first."
                      : "Save backups use Ludusavi, a free tool that knows where thousands of games keep their saves. Ember downloads it once and checks it."

    Btn { visible: !sheet.vault.ready; main: true; text: "Set up save backups"; enabled: !sheet.vault.busy; onClicked: ember.backups.setUp() }
    Btn { visible: sheet.vault.ready && (sheet.found?.known ?? true); main: true; text: "Back up now"; width: Theme.px(220); enabled: !sheet.vault.busy; onClicked: ember.backups.backUp(sheet.game.key) }
    Txt { text: sheet.vault.busy ? `${sheet.vault.busy}…` : ""; visible: text; color: Theme.flame }
    Txt {
        visible: sheet.vault.ready && !sheet.vault.busy && sheet.found !== null && sheet.found.copies.length === 0
        width: parent.width; wrapMode: Text.Wrap; color: Theme.muted
        text: sheet.found?.known ? "No copies yet." : "Ludusavi doesn't know where this game keeps its saves, so it can't be backed up. Its own cloud saves may still work."
    }
    Column {
        visible: (sheet.found?.copies.length ?? 0) > 0
        width: parent.width
        spacing: Theme.px(10)
        Repeater {
            model: sheet.found?.copies ?? []
            RowLayout {
                id: copy
                required property var modelData
                required property int index
                readonly property bool asking: sheet.sure === modelData.id
                width: parent.width
                Txt { text: copy.modelData.when + (copy.index ? "" : "     newest"); size: 19; Layout.fillWidth: true }
                Btn { visible: copy.asking; quiet: true; text: "Cancel"; onClicked: sheet.sure = "" }
                Btn {
                    text: copy.asking ? "Yes, put these saves back" : "Put back"
                    main: copy.asking
                    enabled: !sheet.vault.busy
                    onClicked: if (copy.asking) { sheet.sure = ""; ember.backups.restore(sheet.game.key, copy.modelData.id) } else sheet.sure = copy.modelData.id
                }
            }
        }
    }
    Connections { target: ember.backups; function onListed(key, found) { if (key === sheet.game.key) sheet.found = found } }
}
