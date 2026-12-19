import MatchTheme 1.0
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Rectangle {
    id: panel
    property bool drawMode: false
    readonly property string selectedId: (flow.state && flow.state.selectedTerrainId) ? flow.state.selectedTerrainId : ""
    readonly property var selectedRow: (flow.state && flow.state.selectedTerrain) ? flow.state.selectedTerrain : ({})
    property bool confirmDelete: false

    radius: Theme.radiusLg
    color: Theme.bgSurface
    border.color: drawMode ? Theme.modeTerrainBorder : Theme.border

    function loadSelected() {
        confirmDelete = false
        terrainFields.load(String(selectedRow.label || ""), String(selectedRow.kind || "blocking"),
                           String(selectedRow.heightRaw || ""))
    }

    onSelectedIdChanged: loadSelected()
    onVisibleChanged: {
        if (!visible) {
            confirmDelete = false
        } else {
            loadSelected()
        }
    }

    Connections {
        target: flow
        function onTerrainLoaded() { panel.loadSelected() }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 14
        spacing: 10

        // Header
        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            Rectangle {
                width: 8; height: 8; radius: 4
                color: Theme.modeTerrainDot
            }
            Text {
                text: panel.drawMode ? "Saved terrain" : "Terrain information"
                color: Theme.ink
                font.family: Theme.fontDisplay
                font.pixelSize: Theme.textLg
                font.weight: Font.DemiBold
                Layout.fillWidth: true
                elide: Text.ElideRight
            }
            Rectangle {
                implicitWidth: countTxt.implicitWidth + 12
                implicitHeight: 20
                radius: height / 2
                color: Theme.modeTerrainSoft
                border.color: Theme.modeTerrainBorder
                Text {
                    id: countTxt
                    anchors.centerIn: parent
                    text: String((flow.terrainRows || []).length)
                    color: Theme.modeTerrain
                    font.family: Theme.fontMono
                    font.pixelSize: Theme.textXs
                    font.weight: Font.DemiBold
                }
            }
            ConsoleButton {
                objectName: "closeTerrainPanel"
                visible: !panel.drawMode || panel.selectedId.length > 0
                text: "Close"
                variant: "subtle"
                implicitHeight: 26
                onClicked: flow.closeTerrainInfo()
            }
        }

        Text {
            visible: panel.drawMode
            text: "Click a saved terrain below to edit attributes or delete it, or click the board to draw a new polygon."
            color: Theme.inkMuted
            font.pixelSize: Theme.textXs
            wrapMode: Text.WordWrap
            Layout.fillWidth: true
        }

        Rectangle { Layout.fillWidth: true; height: 1; color: Theme.borderSoft }

        // Saved terrain list
        ScrollView {
            Layout.fillWidth: true
            Layout.fillHeight: panel.selectedId.length === 0
            Layout.preferredHeight: panel.selectedId.length > 0 ? Math.min(185, Math.max(66, listCol.implicitHeight + 6)) : -1
            contentWidth: availableWidth
            clip: true
            ScrollBar.horizontal.policy: ScrollBar.AlwaysOff

            Column {
                id: listCol
                width: parent.width
                spacing: 6

                Repeater {
                    model: flow.terrainRows
                    delegate: Rectangle {
                        id: tCard
                        required property var modelData
                        readonly property bool isSel: modelData.id === panel.selectedId
                        objectName: "terrainRow_" + modelData.id
                        width: parent.width
                        height: cardBody.implicitHeight + 14
                        radius: Theme.radiusSm
                        color: isSel ? Theme.accentSoft : (rowMouse.containsMouse ? Theme.bgElevated : Theme.bgSubtle)
                        border.width: isSel ? 1.5 : 1
                        border.color: isSel ? Theme.selection : (rowMouse.containsMouse ? Theme.borderStrong : Theme.border)
                        clip: true

                        Rectangle {
                            width: 3.5
                            height: parent.height
                            anchors.left: parent.left
                            color: tCard.modelData.color || Theme.modeTerrainDot
                        }

                        ColumnLayout {
                            id: cardBody
                            anchors.verticalCenter: parent.verticalCenter
                            anchors.left: parent.left
                            anchors.right: parent.right
                            anchors.leftMargin: 11
                            anchors.rightMargin: 9
                            spacing: 2

                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 6
                                Text {
                                    text: tCard.modelData.label
                                    color: Theme.ink
                                    font.pixelSize: Theme.textSm
                                    font.weight: Font.DemiBold
                                    Layout.fillWidth: true
                                    elide: Text.ElideRight
                                }
                                Text {
                                    text: tCard.modelData.id
                                    color: tCard.isSel ? Theme.selection : Theme.inkMuted
                                    font.family: Theme.fontMono
                                    font.pixelSize: Theme.textXs
                                }
                            }

                            Text {
                                text: tCard.modelData.kindLabel + " · H " + tCard.modelData.heightText + " · " + tCard.modelData.areaText
                                color: Theme.inkSecondary
                                font.pixelSize: Theme.textXs
                                Layout.fillWidth: true
                                elide: Text.ElideRight
                            }
                        }

                        MouseArea {
                            id: rowMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: flow.selectTerrain(tCard.modelData.id, true)
                        }
                    }
                }

                Text {
                    visible: (flow.terrainRows || []).length === 0
                    width: parent.width
                    text: "No terrain saved yet. Click ≥ 3 vertices on the board, then click Save polygon."
                    color: Theme.inkMuted
                    font.pixelSize: Theme.textXs
                    wrapMode: Text.WordWrap
                }
            }
        }

        // Selected terrain editor (modeled after UnitInfoPanel)
        Rectangle {
            visible: panel.selectedId.length > 0
            Layout.fillWidth: true
            height: 1
            color: Theme.borderSoft
        }

        ScrollView {
            visible: panel.selectedId.length > 0
            Layout.fillWidth: true
            Layout.fillHeight: true
            contentWidth: availableWidth
            clip: true
            ScrollBar.horizontal.policy: ScrollBar.AlwaysOff

            ColumnLayout {
                width: parent.width
                spacing: 10

                // Metadata strip
                Rectangle {
                    Layout.fillWidth: true
                    implicitHeight: metaRow.implicitHeight + 12
                    radius: Theme.radiusSm
                    color: Theme.bgSubtle
                    border.color: Theme.borderSoft
                    RowLayout {
                        id: metaRow
                        anchors.fill: parent
                        anchors.margins: 6
                        spacing: 6
                        Rectangle {
                            width: 8; height: 8; radius: 4
                            color: (panel.selectedRow && panel.selectedRow.color) ? panel.selectedRow.color : Theme.modeTerrainDot
                        }
                        Text {
                            text: panel.selectedId + " · " + ((panel.selectedRow && panel.selectedRow.areaText) ? panel.selectedRow.areaText : "")
                            color: Theme.inkSecondary
                            font.family: Theme.fontMono
                            font.pixelSize: Theme.textXs
                            Layout.fillWidth: true
                            elide: Text.ElideRight
                        }
                    }
                }

                TerrainFields {
                    id: terrainFields
                    editing: true
                    Layout.fillWidth: true
                }
            }
        }

        ErrorBanner {
            visible: panel.selectedId.length > 0 && message.length > 0
            message: flow.formError
        }

        // Inline two-step delete confirmation banner
        Rectangle {
            visible: panel.selectedId.length > 0 && panel.confirmDelete
            Layout.fillWidth: true
            implicitHeight: delConfirmCol.implicitHeight + 14
            radius: Theme.radiusSm
            color: Theme.dangerSoft
            border.color: Theme.dangerBorder
            ColumnLayout {
                id: delConfirmCol
                anchors.fill: parent
                anchors.margins: 7
                spacing: 6
                Text {
                    text: "Delete " + panel.selectedId + " (" + ((panel.selectedRow && panel.selectedRow.label) ? panel.selectedRow.label : "terrain") + ")?"
                    color: Theme.ink
                    font.pixelSize: Theme.textXs
                    font.weight: Font.DemiBold
                    wrapMode: Text.WordWrap
                    Layout.fillWidth: true
                }
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 6
                    ConsoleButton {
                        objectName: "cancelDeleteTerrain"
                        text: "Cancel"
                        variant: "subtle"
                        implicitHeight: 28
                        Layout.fillWidth: true
                        onClicked: panel.confirmDelete = false
                    }
                    ConsoleButton {
                        objectName: "confirmDeleteTerrain"
                        text: "Confirm delete"
                        variant: "danger"
                        implicitHeight: 28
                        Layout.fillWidth: true
                        onClicked: {
                            const tid = panel.selectedId
                            panel.confirmDelete = false
                            flow.deleteTerrain(tid)
                        }
                    }
                }
            }
        }

        // Primary footer buttons
        RowLayout {
            visible: panel.selectedId.length > 0 && !panel.confirmDelete
            Layout.fillWidth: true
            spacing: 8
            ConsoleButton {
                objectName: "deleteTerrainButton"
                text: "Delete"
                variant: "dangerSubtle"
                Layout.fillWidth: true
                onClicked: panel.confirmDelete = true
            }
            ConsoleButton {
                objectName: "saveTerrainEditButton"
                text: "Save"
                primary: true
                Layout.fillWidth: true
                onClicked: flow.saveTerrain(terrainFields.values(), panel.selectedId)
            }
        }
    }
}
