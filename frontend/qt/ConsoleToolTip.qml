import MatchTheme 1.0
import QtQuick
import QtQuick.Controls

ToolTip {
    id: tip
    required property Item host
    required property bool showing
    property bool canvasStyle: false
    property real maximumWidth: 420
    parent: host
    visible: host.visible && showing && text.length > 0
    focus: false
    modal: false
    closePolicy: Popup.NoAutoClose
    margins: 8
    padding: 8
    delay: 0
    width: Math.max(1, Math.min(implicitWidth, maximumWidth, (host.Window.window?.width ?? 436) - 16))
    x: (host.width - width) / 2
    y: -height - 8
    contentItem: Text {
        text: tip.text
        textFormat: Text.PlainText
        wrapMode: Text.Wrap
        font.family: Theme.fontBody
        font.pixelSize: Theme.textSm
        color: tip.canvasStyle ? Theme.canvasGlassInk : Theme.ink
    }
    background: Rectangle {
        radius: Theme.radiusSm
        color: tip.canvasStyle ? Theme.canvasGlass : Theme.bgElevated
        border.color: tip.canvasStyle ? Theme.canvasGlassBorder : Theme.borderStrong
    }
}
