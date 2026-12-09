import MatchTheme 1.0
import QtQuick
import QtQuick.Layouts

Rectangle {
    id: banner
    required property string message
    property int fontSize: Theme.textXs

    visible: message.length > 0
    Layout.fillWidth: true
    implicitHeight: errorText.implicitHeight + 12
    radius: Theme.radiusSm
    color: Theme.dangerSoft
    border.color: Theme.dangerBorder

    Text {
        id: errorText
        anchors.fill: parent
        anchors.margins: 6
        text: banner.message
        color: Theme.modeRecovery
        wrapMode: Text.WordWrap
        font.pixelSize: banner.fontSize
    }
}
