import MatchTheme 1.0
import QtQuick
import QtQuick.Layouts

Item {
    id: badgeLayer
    property var badges: []
    property string selectedUnitId: ""
    property string targetUnitId: ""
    property string selectedTerrainId: ""
    property int hoverObjectId: -1

    // Pointer coordinates and delegate geometry share the painted surface.
    function hitIndex(px, py, unitsOnly) {
        if (!visible || px < 0 || py < 0 || px >= width || py >= height)
            return -1
        for (let i = pills.count - 1; i >= 0; --i) {
            const item = pills.itemAt(i)
            if (!item || !item.visible || !(item.isUnit || (!unitsOnly && item.isTerrain)))
                continue
            const r = Math.min(item.radius, item.width / 2, item.height / 2)
            const dx = Math.max(0, Math.abs(px - item.x - item.width / 2) - item.width / 2 + r)
            const dy = Math.max(0, Math.abs(py - item.y - item.height / 2) - item.height / 2 + r)
            if (dx * dx + dy * dy <= r * r)
                return i
        }
        return -1
    }

    Repeater {
        id: pills
        model: badgeLayer.badges
        Rectangle {
            id: pill
            required property var modelData
            readonly property bool isTerrain: modelData.kind === "terrain"
            readonly property bool isUnit: modelData.kind === "unit"
            readonly property bool isDropHover: isUnit && badgeLayer.hoverObjectId > 0 && modelData.objectId === badgeLayer.hoverObjectId
            readonly property bool isSelected: isTerrain
                ? (Boolean(modelData.active) || (badgeLayer.selectedTerrainId.length > 0 && modelData.unitId === badgeLayer.selectedTerrainId))
                : (isUnit && (Boolean(modelData.active) || (badgeLayer.selectedUnitId.length > 0 && modelData.unitId === badgeLayer.selectedUnitId)))
            readonly property bool isTarget: isUnit && badgeLayer.targetUnitId.length > 0 && modelData.unitId === badgeLayer.targetUnitId
            readonly property bool isNeedsWork: isUnit && ((modelData.unitId || "").length === 0 || Boolean(modelData.unconfirmed))
            readonly property real targetH: Math.max(18, Math.round(modelData.h * badgeLayer.height))
            readonly property real targetW: Math.max(row.implicitWidth + 14, Math.round(modelData.w * badgeLayer.width))

            width: targetW
            height: targetH
            x: Math.max(2, Math.min(badgeLayer.width - width - 2,
               (modelData.x + modelData.w * 0.5) * badgeLayer.width - width * 0.5))
            y: Math.max(2, Math.min(badgeLayer.height - height - 2,
               (modelData.y + modelData.h * 0.5) * badgeLayer.height - height * 0.5))
            radius: height / 2
            color: isDropHover ? Theme.badgeDropFill
                 : isSelected ? Theme.badgeSelectedFill
                 : isNeedsWork ? Theme.badgeNeedsWorkFill
                 : (isTerrain ? Theme.badgeTerrainFill : Theme.badgeFill)
            border.width: isDropHover ? 2 : (isSelected || isTarget || isNeedsWork) ? 1.5 : 1
            border.color: isDropHover ? "#36d399"
                        : isSelected ? Theme.overlaySelection
                        : isTarget ? "#36d399"
                        : isNeedsWork ? "#ff9150"
                        : !isUnit ? modelData.border
                        : Theme.badgeBorder

            RowLayout {
                id: row
                anchors.centerIn: parent
                spacing: 5

                Rectangle {
                    visible: (pill.modelData.dot || "").length > 0 || pill.isNeedsWork
                    width: Math.max(6, Math.round(pill.height * 0.34))
                    height: width
                    radius: width / 2
                    color: (pill.modelData.dot || "").length > 0 ? pill.modelData.dot : "#ff9150"
                }

                Text {
                    text: pill.modelData.text
                    color: pill.isSelected ? Theme.overlaySelection : Theme.badgeInk
                    font.family: Theme.fontBody
                    font.pixelSize: Math.max(10, Math.min(12, Math.round(pill.height * 0.55)))
                    font.weight: Font.DemiBold
                }
            }
        }
    }
}
