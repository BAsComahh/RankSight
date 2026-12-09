import MatchTheme 1.0
import QtQuick
import QtQuick.Controls

Dialog {
    id: dialog
    property bool headerDivider: false

    anchors.centerIn: Overlay.overlay
    modal: true
    Overlay.modal: Rectangle { color: Theme.scrim }

    background: Rectangle {
        color: Theme.bgSurface
        radius: Theme.radiusLg
        border.color: Theme.borderStrong
    }

    header: Rectangle {
        implicitHeight: dialog.headerDivider ? 46 : 44
        color: "transparent"
        Text {
            anchors.verticalCenter: parent.verticalCenter
            anchors.left: parent.left
            anchors.leftMargin: 18
            text: dialog.title
            color: Theme.ink
            font.family: Theme.fontDisplay
            font.pixelSize: Theme.textLg
            font.weight: Font.DemiBold
        }
        Rectangle {
            visible: dialog.headerDivider
            anchors.bottom: parent.bottom
            width: parent.width
            height: 1
            color: Theme.borderSoft
        }
    }
}
