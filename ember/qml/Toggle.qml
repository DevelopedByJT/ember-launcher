import QtQuick
import QtQuick.Controls.Basic
import "."

Switch {
    id: toggle
    property string setting
    checked: ember.settings[setting] ?? false
    onToggled: if (setting) ember.setSetting(setting, checked)
    Keys.onReturnPressed: click()
    indicator: Rectangle {
        implicitWidth: Theme.px(56); implicitHeight: Theme.px(30)
        radius: height / 2
        color: toggle.checked ? Theme.ember : Theme.cinder
        border { width: toggle.visualFocus ? Theme.px(3) : 0; color: Theme.text }
        Rectangle {
            x: toggle.checked ? parent.width - width - Theme.px(4) : Theme.px(4)
            anchors.verticalCenter: parent.verticalCenter
            width: Theme.px(22); height: width; radius: width / 2
            color: Theme.text
            Behavior on x { NumberAnimation { duration: Theme.speed } }
        }
    }
}
