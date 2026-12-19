import MatchTheme 1.0
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Rectangle {
    id: panel
    required property var state
    required property Item dragLayer
    signal importRequested(string side)
    readonly property var entryProgress: ui.catalogProgress
    readonly property var unassignedList: state.unassigned || []
    readonly property var unconfirmedList: state.unconfirmed || []
    readonly property bool allReady: state.total > 0 && state.assigned === state.total && unconfirmedList.length === 0

    radius: Theme.radiusLg
    color: Theme.bgSurface
    border.color: Theme.border

    component PendingLabel: Text {
        color: Theme.warning
        font.pixelSize: Theme.textXs
        font.weight: Font.DemiBold
        height: 24
        verticalAlignment: Text.AlignVCenter
    }

    Component {
        id: pendingChip
        Rectangle {
            required property var modelData
            width: chipText.implicitWidth + 14
            height: 24
            radius: Theme.radiusSm
            color: modelData.id === panel.state.selected ? Theme.accentSoft : Theme.bgSubtle
            border.color: modelData.id === panel.state.selected ? Theme.accentBorder : Theme.warning
            Text {
                id: chipText
                anchors.centerIn: parent
                text: modelData.label
                color: Theme.ink
                font.family: Theme.fontMono
                font.pixelSize: Theme.textXs
            }
            MouseArea {
                anchors.fill: parent
                enabled: panel.state.editable
                cursorShape: Qt.PointingHandCursor
                onClicked: ui.selectMask(modelData.id)
            }
        }
    }

    component EntryText: Item {
        id: entry
        required property var entryData
        required property color sideColor
        property var progress: null
        property bool floating: false
        implicitHeight: content.implicitHeight

        Column {
            id: content
            anchors.verticalCenter: parent.verticalCenter
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.leftMargin: entry.floating ? 9 : 10
            anchors.rightMargin: entry.floating ? 9 : 8
            spacing: 2

            Item {
                width: parent.width
                height: Math.max(badge.implicitHeight, points.implicitHeight)
                visible: badge.text.length > 0 || points.text.length > 0
                Text {
                    id: badge
                    objectName: entry.floating ? "" : "registrationCardId"
                    anchors.left: parent.left
                    anchors.right: points.left
                    anchors.rightMargin: 4
                    text: entry.entryData.idBadge || ""
                    color: entry.floating ? Theme.canvasGlassInk : entry.sideColor
                    font.family: Theme.fontMono
                    font.pixelSize: Theme.textXs
                    font.weight: Font.DemiBold
                    elide: Text.ElideRight
                }
                Text {
                    id: points
                    objectName: entry.floating ? "" : "registrationCardPoints"
                    anchors.right: parent.right
                    text: entry.entryData.pointsLabel || ""
                    color: entry.floating ? Theme.canvasGlassInk : Theme.inkSecondary
                    font.family: Theme.fontMono
                    font.pixelSize: Theme.textXs
                }
            }

            Text {
                width: parent.width
                text: entry.entryData.title
                color: entry.floating ? Theme.canvasGlassInk : Theme.ink
                font.pixelSize: Theme.textXs
                font.weight: Font.DemiBold
                wrapMode: Text.WordWrap
                maximumLineCount: 2
                elide: Text.ElideRight
            }

            Text {
                width: parent.width
                visible: (entry.entryData.subtitle || "").length > 0
                text: entry.entryData.subtitle || ""
                color: entry.floating ? Theme.canvasGlassInkSecondary : Theme.inkSecondary
                font.pixelSize: Theme.textXs
                wrapMode: Text.WordWrap
                maximumLineCount: 2
                elide: Text.ElideRight
            }

            Text {
                objectName: entry.floating ? "" : "registrationCardProgress"
                width: parent.width
                visible: entry.progress !== null
                text: entry.progress ? entry.progress.label : ""
                color: entry.progress && entry.progress.unconfirmed ? Theme.warning
                       : (entry.progress && entry.progress.assigned ? Theme.success : Theme.inkSecondary)
                font.family: entry.progress && entry.progress.assigned ? Theme.fontBody : Theme.fontMono
                font.pixelSize: Theme.text2xs
                elide: Text.ElideRight
            }
        }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 14
        spacing: 10

        RowLayout {
            Layout.fillWidth: true
            Text {
                text: "Assign a unit"
                color: Theme.ink
                font.family: Theme.fontDisplay
                font.pixelSize: Theme.textLg
                font.weight: Font.DemiBold
                Layout.fillWidth: true
            }
            Rectangle {
                implicitWidth: countBadge.implicitWidth + 14
                implicitHeight: 22
                radius: height / 2
                color: panel.allReady ? Theme.successSoft : Theme.bgTrack
                border.color: panel.allReady ? Theme.successBorder
                              : (panel.unconfirmedList.length > 0 ? Theme.warning : Theme.borderSoft)
                Text {
                    id: countBadge
                    anchors.centerIn: parent
                    text: panel.state.assigned + " / " + panel.state.total
                    color: panel.allReady ? Theme.success
                           : (panel.unconfirmedList.length > 0 ? Theme.warning : Theme.inkSecondary)
                    font.family: Theme.fontMono
                    font.pixelSize: Theme.textXs
                    font.weight: Font.DemiBold
                }
            }
        }

        Text {
            text: "Select a mask, then click or drag a card onto it."
            color: Theme.inkMuted
            font.pixelSize: Theme.textXs
            wrapMode: Text.WordWrap
            Layout.fillWidth: true
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 10

            Repeater {
                model: ["A", "B"]
                ColumnLayout {
                    id: sideColumn
                    required property string modelData
                    readonly property string side: modelData
                    readonly property bool isA: side === "A"
                    readonly property color sideColor: isA ? Theme.sideA : Theme.sideB
                    readonly property color sideSoft: isA ? Theme.sideASoft : Theme.sideBSoft
                    readonly property var listModel: isA ? ui.catalogA : ui.catalogB

                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Layout.preferredWidth: 1
                    Layout.minimumWidth: 0
                    spacing: 8

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 6
                        Rectangle {
                            width: 22; height: 22; radius: Theme.radiusSm
                            color: sideColumn.sideColor
                            Text {
                                anchors.centerIn: parent
                                text: sideColumn.side
                                color: Theme.sideChipInk
                                font.pixelSize: Theme.textXs
                                font.weight: Font.DemiBold
                            }
                        }
                        Text {
                            text: "List " + sideColumn.side
                            color: Theme.inkSecondary
                            font.pixelSize: Theme.textSm
                            font.weight: Font.DemiBold
                            Layout.fillWidth: true
                        }
                    }

                    ConsoleButton {
                        objectName: "import" + sideColumn.side
                        text: "Import " + sideColumn.side
                        variant: "subtle"
                        implicitHeight: 30
                        Layout.fillWidth: true
                        enabled: panel.state.editable
                        onClicked: panel.importRequested(sideColumn.side)
                    }

                    ScrollView {
                        Layout.fillHeight: true
                        Layout.fillWidth: true
                        Layout.minimumWidth: 0
                        contentWidth: availableWidth
                        clip: true
                        ScrollBar.horizontal.policy: ScrollBar.AlwaysOff

                        Column {
                            width: parent.width
                            spacing: 6

                            Repeater {
                                model: panel.visible ? sideColumn.listModel : 0
                                delegate: Rectangle {
                                    id: card
                                    required property var modelData
                                    readonly property var progress: panel.entryProgress[modelData.cardKey || modelData.entryId || modelData.id] || null
                                    objectName: "registrationCard_" + (modelData.entryId || modelData.id)
                                    width: parent.width
                                    height: Math.max(48, entryText.implicitHeight + 12)
                                    radius: Theme.radiusSm
                                    color: pointer.containsMouse ? sideColumn.sideSoft : Theme.bgSubtle
                                    border.color: pointer.containsMouse ? sideColumn.sideColor
                                                  : (progress && progress.assigned && !progress.unconfirmed ? Theme.borderSoft : "transparent")
                                    opacity: panel.state.ready && panel.state.editable ? 1 : 0.52
                                    clip: true

                                    Rectangle {
                                        width: 3
                                        height: parent.height
                                        anchors.left: parent.left
                                        color: sideColumn.sideColor
                                    }

                                    EntryText {
                                        id: entryText
                                        anchors.fill: parent
                                        entryData: card.modelData
                                        sideColor: sideColumn.sideColor
                                        progress: card.progress
                                    }

                                    MouseArea {
                                        id: pointer
                                        property real grabX: 10
                                        property real grabY: 10
                                        anchors.fill: parent
                                        hoverEnabled: true
                                        preventStealing: true
                                        enabled: panel.state.ready && panel.state.editable
                                        cursorShape: enabled ? Qt.PointingHandCursor : Qt.ArrowCursor
                                        drag.target: ghost
                                        drag.threshold: 8
                                        drag.smoothed: false
                                        onPressed: {
                                            grabX = mouseX
                                            grabY = mouseY
                                            const p = card.mapToItem(panel.dragLayer, mouseX, mouseY)
                                            ghost.x = p.x - grabX
                                            ghost.y = p.y - grabY
                                        }
                                        onReleased: {
                                            if (panel.visible) ghost.Drag.drop()
                                            ui.clearHover()
                                        }
                                        onCanceled: ui.clearHover()
                                        onClicked: ui.assign(card.modelData.id, card.modelData.entryId || "")
                                    }

                                    Rectangle {
                                        id: ghost
                                        objectName: "catalogDragGhost"
                                        parent: panel.dragLayer
                                        width: card.width
                                        height: card.height
                                        radius: Theme.radiusSm
                                        z: 100
                                        visible: panel.visible && pointer.drag.active
                                        color: Theme.canvasGlass
                                        border.color: sideColumn.sideColor
                                        border.width: 1
                                        property string typeId: card.modelData.id
                                        property string entryId: card.modelData.entryId || ""
                                        Drag.active: panel.visible && pointer.drag.active
                                        Drag.keys: ["unit-type"]
                                        Drag.hotSpot.x: pointer.grabX
                                        Drag.hotSpot.y: pointer.grabY

                                        EntryText {
                                            anchors.fill: parent
                                            entryData: card.modelData
                                            sideColor: sideColumn.sideColor
                                            progress: card.progress
                                            floating: true
                                        }

                                        Rectangle {
                                            x: pointer.grabX - 4
                                            y: pointer.grabY - 4
                                            width: 8
                                            height: 8
                                            radius: 4
                                            color: Theme.catalogDropAccent
                                            border.color: Theme.catalogDropBorder
                                            border.width: 1
                                        }
                                    }
                                }
                            }

                            Text {
                                width: parent.width
                                visible: sideColumn.listModel.length === 0
                                text: "Import a PDF or JSON list."
                                color: Theme.inkMuted
                                wrapMode: Text.WordWrap
                                font.pixelSize: Theme.textXs
                            }
                        }
                    }
                }
            }
        }

        Rectangle { Layout.fillWidth: true; height: 1; color: Theme.borderSoft }

        // Progress bar for assigned masks
        Rectangle {
            Layout.fillWidth: true
            height: 5
            radius: Theme.radiusXs
            color: Theme.bgTrack
            Rectangle {
                height: parent.height
                radius: Theme.radiusXs
                width: panel.state.total > 0 ? parent.width * Math.min(1, panel.state.assigned / panel.state.total) : 0
                color: panel.allReady ? Theme.success
                       : (panel.unconfirmedList.length > 0 ? Theme.warning : Theme.inkSecondary)
            }
        }

        // Unassigned or edited unconfirmed masks: click a chip to highlight & select that mask.
        Flickable {
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(82, pendingFlow.implicitHeight)
            visible: panel.unassignedList.length > 0 || panel.unconfirmedList.length > 0
            contentWidth: width
            contentHeight: pendingFlow.implicitHeight
            clip: true
            boundsBehavior: Flickable.StopAtBounds

            Flow {
                id: pendingFlow
                width: parent.width
                spacing: 6

                PendingLabel {
                    visible: panel.unassignedList.length > 0
                    text: "Unassigned:"
                }
                Repeater { model: panel.unassignedList; delegate: pendingChip }

                PendingLabel {
                    visible: panel.unconfirmedList.length > 0
                    text: "Re-confirm:"
                }
                Repeater { model: panel.unconfirmedList; delegate: pendingChip }
            }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            Rectangle {
                implicitWidth: selText.implicitWidth + 16
                implicitHeight: 28
                radius: Theme.radiusSm
                color: panel.state.hasSelection ? Theme.accentSoft : Theme.bgSubtle
                border.color: panel.state.hasSelection ? Theme.accentBorder : Theme.border
                Layout.fillWidth: true
                Text {
                    id: selText
                    anchors.centerIn: parent
                    width: parent.width - 14
                    elide: Text.ElideRight
                    horizontalAlignment: Text.AlignHCenter
                    text: panel.state.selectedLabel
                    color: panel.state.hasSelection ? Theme.selection : Theme.inkMuted
                    font.pixelSize: Theme.textSm
                    font.weight: Font.DemiBold
                }
            }
            ConsoleButton {
                text: "Unbind"
                variant: "dangerSubtle"
                implicitHeight: 28
                enabled: panel.state.editable && panel.state.hasSelection
                onClicked: ui.unbind()
            }
        }
    }
}
