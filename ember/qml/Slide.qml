import QtQuick
import QtQuick.Controls.Basic
import "."

// A slider that saves one setting when you let go of it.
Slider {
    id: slide
    required property string setting
    Component.onCompleted: value = ember.settings[setting]
    implicitWidth: Theme.px(240)
    onPressedChanged: if (!pressed) ember.setSetting(setting, value)
    onMoved: if (!pressed) ember.setSetting(setting, value)
    background: Rectangle {
        y: (slide.height - height) / 2
        width: slide.width; height: Theme.px(6); radius: height / 2; color: Theme.cinder
        Rectangle { width: slide.visualPosition * parent.width; height: parent.height; radius: height / 2; color: Theme.ember }
    }
    handle: Rectangle {
        x: slide.visualPosition * (slide.width - width); y: (slide.height - height) / 2
        width: Theme.px(24); height: width; radius: width / 2; color: Theme.text
        border { width: slide.visualFocus ? Theme.px(3) : 0; color: Theme.flame }
    }
}
