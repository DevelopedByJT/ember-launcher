import QtQuick
import QtQuick.Controls.Basic
import "."

// The right-click menu.
Menu {
    id: menu
    property var game: ({})
    signal details(string key)
    signal artwork(string key, string kind)
    signal options(string key)
    signal fix(string key)
    signal collect(var game)
    signal saves(var game)
    signal uninstall(string key)
    signal achievements(string key)
    readonly property bool own: game.store === "windows"                  // you added it yourself
    readonly property bool mine: own || (!!game.ours && game.installed)     // Ember runs it
    function show(chosen) { game = chosen; popup() }

    component Choice: MenuItem {
        id: choice
        implicitHeight: visible ? Theme.px(44) : 0
        activeFocusOnTab: visible       // so arrow keys step over choices that are hidden
        contentItem: Txt { text: choice.text; leftPadding: Theme.px(10); verticalAlignment: Text.AlignVCenter }
        background: Rectangle { radius: Theme.px(8); color: choice.highlighted ? Theme.cinder : "transparent" }
    }
    width: Theme.px(290)
    padding: Theme.px(6)
    background: Rectangle { color: Theme.ash; radius: Theme.radius; border { width: 1; color: Theme.cinder } }

    Choice { text: menu.game.installed ? "Play" : menu.own ? "Finish setting up" : "Install"; visible: !menu.game.running; onTriggered: ember.play(menu.game.key) }
    Choice { text: "Stop the game"; visible: menu.game.running ?? false; onTriggered: ember.windows.stop(menu.game.key) }
    Choice { text: "Game options…"; visible: menu.mine; onTriggered: menu.options(menu.game.key) }
    Choice { text: "Fix this game…"; visible: menu.mine; onTriggered: menu.fix(menu.game.key) }
    Choice {
        readonly property bool loved: (menu.game.groups ?? []).includes("Favourites")
        text: loved ? "Remove from favourites" : "Add to favourites"
        onTriggered: ember.setGroup(menu.game.key, "Favourites", !loved)
    }
    Choice { text: "Collections…"; onTriggered: menu.collect(menu.game) }
    Choice { text: "Achievements…"; visible: ["steam", "nexus", "epic", "gog"].includes(menu.game.store); onTriggered: menu.achievements(menu.game.key) }
    Choice { text: "Back up or restore saves…"; visible: (menu.game.installed ?? false) && menu.game.store !== "emulated"; onTriggered: menu.saves(menu.game) }
    Choice { text: "Show in Library"; onTriggered: menu.details(menu.game.key) }
    Choice { text: "Change cover…"; onTriggered: menu.artwork(menu.game.key, "cover") }
    Choice { text: "Change background…"; onTriggered: menu.artwork(menu.game.key, "hero") }
    Choice { text: "Open game folder"; visible: menu.game.installed ?? false; onTriggered: ember.openGameFolder(menu.game.key) }
    Choice { text: "See ProtonDB reports"; visible: (menu.game.steamId ?? "") !== ""; onTriggered: ember.hub.open(`https://www.protondb.com/app/${menu.game.steamId}`) }
    Choice { text: menu.game.hidden ? "Stop hiding this game" : "Hide this game"; onTriggered: ember.setGroup(menu.game.key, "Hidden", !menu.game.hidden) }
    Choice { text: "Remove from Ember"; visible: menu.own && !menu.game.running; onTriggered: ember.windows.remove(menu.game.key) }
    Choice { text: menu.game.shared ? "Hand back to Heroic…" : "Uninstall…"; visible: menu.mine && !menu.own && !menu.game.running; onTriggered: menu.uninstall(menu.game.key) }
}
