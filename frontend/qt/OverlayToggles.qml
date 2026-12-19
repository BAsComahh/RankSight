import MatchTheme 1.0
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: root
    required property var uiState
    property string prefix: ""
    property bool showMasksPill: true
    property bool showTraysPill: true
    property bool showLabelsPill: true
    property bool showTerrainPill: true
    readonly property bool anyOverlay: Boolean(uiState && uiState.anyOverlay)
    readonly property bool masksOn: Boolean(uiState && uiState.masks)
    readonly property bool traysOn: Boolean(uiState && uiState.trays)
    readonly property bool labelsOn: Boolean(uiState && uiState.labels)
    readonly property bool terrainOn: Boolean(uiState && uiState.terrain)

    implicitWidth: stripRow.implicitWidth + 6
    implicitHeight: 32

    component LayerChip: Button {
        id: pill
        hoverEnabled: true
        required property string iconKind
        property bool checkedState: true
        property string tooltipText: ""
        implicitHeight: 28
        leftPadding: 7
        rightPadding: 7
        Accessible.checkable: true
        Accessible.checked: checkedState
        Accessible.name: text || tooltipText
        ConsoleToolTip { host: pill; showing: pill.hovered; text: pill.tooltipText; delay: 420 }
        background: Rectangle {
            radius: height / 2
            color: pill.checkedState ? (pill.hovered ? Theme.borderStrong : Theme.layerActive)
                 : pill.hovered ? Theme.bgSubtle : "transparent"
            border.width: pill.visualFocus ? 2 : 0
            border.color: Theme.selection
        }
        contentItem: RowLayout {
            spacing: 4
            ConsoleIcon {
                kind: pill.iconKind
                ink: pill.checkedState ? Theme.ink : Theme.inkMuted
            }
            Text {
                text: pill.text
                font.family: Theme.fontBody
                font.pixelSize: Theme.textSm
                font.weight: pill.checkedState ? Font.DemiBold : Font.Normal
                color: pill.checkedState ? Theme.ink : Theme.inkMuted
            }
        }
    }

    Row {
        id: stripRow
        anchors.centerIn: parent
        spacing: 2

        LayerChip {
            objectName: root.prefix + "OverlayAll"
            text: "Overlays"
            iconKind: "layers"
            checkedState: root.anyOverlay
            tooltipText: root.anyOverlay ? "Hide all overlays (O)" : "Restore overlays (O)"
            onClicked: ui.toggleAllOverlays()
        }

        Rectangle {
            width: 1
            height: 16
            anchors.verticalCenter: parent.verticalCenter
            color: Theme.border
        }

        LayerChip {
            objectName: root.prefix + "OverlayMasks"
            visible: root.showMasksPill
            text: "Masks"
            iconKind: "masks"
            checkedState: root.masksOn
            tooltipText: "Show or hide unit segmentation masks"
            onClicked: ui.setOverlay("masks", !root.masksOn)
        }
        LayerChip {
            objectName: root.prefix + "OverlayTrays"
            visible: root.showTraysPill
            text: "Trays"
            iconKind: "trays"
            checkedState: root.traysOn
            tooltipText: "Show or hide fitted unit trays"
            onClicked: ui.setOverlay("trays", !root.traysOn)
        }
        LayerChip {
            objectName: root.prefix + "OverlayLabels"
            visible: root.showLabelsPill
            text: "Labels"
            iconKind: "labels"
            checkedState: root.labelsOn
            tooltipText: "Show or hide unit and terrain name badges"
            onClicked: ui.setOverlay("labels", !root.labelsOn)
        }
        LayerChip {
            objectName: root.prefix + "OverlayTerrain"
            visible: root.showTerrainPill
            text: "Terrain"
            iconKind: "terrain"
            checkedState: root.terrainOn
            tooltipText: "Show or hide saved terrain polygons and labels"
            onClicked: ui.setOverlay("terrain", !root.terrainOn)
        }
    }
}
