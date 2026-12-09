import MatchTheme 1.0
import QtQuick
import QtQuick.Layouts

Item {
    id: overlay
    required property var query
    property rect imageRect: Qt.rect(0, 0, width, height)
    visible: query.showDistance

    Rectangle {
        x: pill.x; y: pill.y + 4
        width: pill.width; height: pill.height
        radius: pill.radius; color: Theme.bgShadow
    }

    Rectangle {
        id: pill
        objectName: "distanceLabel"
        width: Math.min(contentCol.implicitWidth + 24, Math.max(0, overlay.width - 12))
        height: contentCol.implicitHeight + 12
        x: Math.max(6, Math.min(overlay.width - width - 6, overlay.imageRect.x + overlay.query.labelX * overlay.imageRect.width - width / 2))
        y: Math.max(6, Math.min(overlay.height - height - 6, overlay.imageRect.y + overlay.query.labelY * overlay.imageRect.height - height / 2))
        radius: height / 2
        color: Theme.bgGlass
        border.color: Theme.selection
        border.width: 1.5

        Column {
            id: contentCol
            anchors.centerIn: parent
            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                text: overlay.query.metric
                color: Theme.selection
                font.family: Theme.fontBody
                font.pixelSize: Theme.textMd
                font.weight: Font.DemiBold
            }
        }
    }
}
