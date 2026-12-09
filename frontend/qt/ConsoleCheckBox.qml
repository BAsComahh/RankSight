import MatchTheme 1.0
import QtQuick
import QtQuick.Controls

CheckBox {
    id: control
    spacing: 8
    padding: 2

    indicator: Rectangle {
        implicitWidth: 18
        implicitHeight: 18
        x: control.leftPadding
        y: parent.height / 2 - height / 2
        radius: Theme.radiusXs
        color: control.checked ? Theme.accent
             : (control.hovered ? Theme.bgSubtle : Theme.bgTrack)
        border.width: (control.checked || control.visualFocus) ? 1.5 : 1
        border.color: control.visualFocus ? Theme.selection
                    : control.checked ? Theme.accentBorder
                    : Theme.borderStrong

        Canvas {
            id: mark
            anchors.fill: parent
            visible: control.checked
            antialiasing: true
            property color strokeColor: Theme.inkOnAccent
            onStrokeColorChanged: requestPaint()
            onVisibleChanged: if (visible) requestPaint()
            onPaint: {
                const ctx = getContext("2d")
                ctx.clearRect(0, 0, width, height)
                ctx.strokeStyle = String(strokeColor)
                ctx.lineWidth = 2.1
                ctx.lineCap = "round"
                ctx.lineJoin = "round"
                ctx.beginPath()
                ctx.moveTo(4.5, 9.2)
                ctx.lineTo(7.8, 12.6)
                ctx.lineTo(13.6, 5.6)
                ctx.stroke()
            }
        }
    }

    contentItem: Text {
        leftPadding: control.indicator.width + control.spacing
        text: control.text
        color: control.enabled ? Theme.ink : Theme.inkMuted
        font.family: Theme.fontBody
        font.pixelSize: Theme.textSm
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
    }
}
