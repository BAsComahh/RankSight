import MatchTheme 1.0
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Rectangle {
    id: panel
    readonly property bool manualReady: Boolean(flow.state.hasCandidate) && !Boolean(flow.state.review)
    radius: Theme.radiusLg
    color: Theme.bgSurface
    border.color: Theme.border

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 14
        spacing: 10

        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            Rectangle {
                width: 8; height: 8; radius: 4
                color: Theme.modeRecoveryDot
            }
            Text {
                text: "Recover unit IDs"
                color: Theme.ink
                font.family: Theme.fontDisplay
                font.pixelSize: Theme.textLg
                font.weight: Font.DemiBold
                Layout.fillWidth: true
            }
        }

        Text {
            text: panel.manualReady
                  ? "Candidate ready · click a unit ID or drag it onto the yellow mask to confirm."
                  : "Draw a candidate with Points, Rectangle, or Four corners, or click a Review unit."
            color: panel.manualReady ? Theme.modeRecovery : Theme.inkMuted
            font.pixelSize: Theme.textXs
            font.weight: panel.manualReady ? Font.DemiBold : Font.Normal
            wrapMode: Text.WordWrap
            Layout.fillWidth: true
        }

        ScrollView {
            Layout.fillWidth: true
            Layout.fillHeight: true
            contentWidth: availableWidth
            clip: true
            ScrollBar.horizontal.policy: ScrollBar.AlwaysOff

            Column {
                width: parent.width
                spacing: 8

                Repeater {
                    model: flow.recoveryRows
                    Rectangle {
                        id: row
                        required property var modelData
                        readonly property bool isA: modelData.side === "A"
                        readonly property bool isReviewing: flow.state.reviewUnitId === modelData.id
                        readonly property bool isTarget: flow.state.targetUnitId === modelData.id
                        readonly property color sideColor: isA ? Theme.sideA : Theme.sideB
                        readonly property color sideSoft: isA ? Theme.sideASoft : Theme.sideBSoft
                        width: parent.width
                        height: Math.max(54, textCol.implicitHeight + 16)
                        radius: Theme.radiusMd
                        color: (pointer.containsMouse || isReviewing || isTarget) ? sideSoft : Theme.bgSubtle
                        border.width: (isReviewing || isTarget) ? 1.5 : 1
                        border.color: isReviewing ? Theme.warning
                                    : (pointer.containsMouse || isTarget) ? sideColor : Theme.border
                        opacity: flow.state.busy ? 0.55 : 1.0
                        clip: true

                        Rectangle {
                            width: 3
                            height: parent.height
                            anchors.left: parent.left
                            color: row.sideColor
                        }

                        RowLayout {
                            anchors.fill: parent
                            anchors.leftMargin: 12
                            anchors.rightMargin: 10
                            spacing: 8

                            Rectangle {
                                width: 22; height: 22; radius: Theme.radiusSm
                                color: row.sideColor
                                Text {
                                    anchors.centerIn: parent
                                    text: row.modelData.side
                                    color: Theme.sideChipInk
                                    font.pixelSize: Theme.textXs
                                    font.weight: Font.DemiBold
                                }
                            }

                            ColumnLayout {
                                id: textCol
                                Layout.fillWidth: true
                                spacing: 2
                                Text {
                                    text: row.modelData.id
                                    color: Theme.ink
                                    font.pixelSize: Theme.textMd
                                    font.weight: Font.DemiBold
                                }
                                Text {
                                    text: row.modelData.name || ""
                                    color: Theme.inkSecondary
                                    font.pixelSize: Theme.textXs
                                    elide: Text.ElideRight
                                    Layout.fillWidth: true
                                }
                                Text {
                                    visible: (row.modelData.subtitle || "").length > 0 && row.modelData.subtitle !== row.modelData.name
                                    text: row.modelData.subtitle || ""
                                    color: Theme.inkMuted
                                    font.pixelSize: Theme.textXs
                                    elide: Text.ElideRight
                                    Layout.fillWidth: true
                                }
                            }

                            Rectangle {
                                visible: row.modelData.status === "review" || row.isTarget || row.modelData.status === "failed"
                                implicitWidth: badgeTxt.implicitWidth + 12
                                implicitHeight: 20
                                radius: height / 2
                                color: row.modelData.status === "review" ? Theme.warningSoft
                                     : row.isTarget ? Theme.accentSoft
                                     : Theme.modeRecoverySoft
                                border.color: row.modelData.status === "review" ? Theme.warningBorder
                                            : row.isTarget ? Theme.accentBorder
                                            : Theme.modeRecoveryBorder
                                Text {
                                    id: badgeTxt
                                    anchors.centerIn: parent
                                    text: row.modelData.status === "review" ? "Review"
                                        : row.isTarget ? (panel.manualReady ? "Confirm" : "Target")
                                        : "Missing"
                                    color: row.modelData.status === "review" ? Theme.warning
                                         : row.isTarget ? Theme.selection
                                         : Theme.modeRecovery
                                    font.pixelSize: Theme.textXs
                                    font.weight: Font.DemiBold
                                }
                            }
                        }

                        MouseArea {
                            id: pointer
                            property real grabX: 10
                            property real grabY: 10
                            anchors.fill: parent
                            hoverEnabled: true
                            preventStealing: true
                            enabled: !flow.state.busy
                            cursorShape: enabled ? Qt.PointingHandCursor : Qt.ArrowCursor
                            drag.target: ghost
                            drag.threshold: 8
                            onPressed: {
                                grabX = mouseX
                                grabY = mouseY
                                ghost.pressInfo = flow.recoveryPress("card", row.modelData.id)
                                const p = row.mapToItem(Overlay.overlay, mouseX, mouseY)
                                ghost.x = p.x - grabX
                                ghost.y = p.y - grabY
                            }
                            onClicked: flow.releaseRecovery(ghost.pressInfo)
                            onReleased: {
                                if (panel.visible) ghost.Drag.drop()
                                flow.clearRecoveryHover()
                            }
                            onCanceled: flow.clearRecoveryHover()
                        }

                        Rectangle {
                            id: ghost
                            parent: Overlay.overlay
                            width: 156
                            height: 38
                            z: 100
                            radius: Theme.radiusMd
                            color: Theme.canvasGlass
                            opacity: 0.88
                            border.color: row.sideColor
                            border.width: 1
                            visible: panel.visible && pointer.drag.active
                            property var pressInfo: ({})
                            Drag.active: panel.visible && pointer.drag.active
                            Drag.keys: ["unit-recovery"]
                            Drag.hotSpot.x: pointer.grabX
                            Drag.hotSpot.y: pointer.grabY

                            Text {
                                anchors.centerIn: parent
                                text: "Confirm " + (ghost.pressInfo.uid || "")
                                color: Theme.canvasGlassInk
                                font.pixelSize: Theme.textSm
                                font.weight: Font.DemiBold
                            }
                        }
                    }
                }

                Text {
                    width: parent.width
                    visible: flow.recoveryRows.length === 0
                    text: "No failed units listed. Select a unit on the board and use Correct to report a tracking error."
                    color: Theme.inkMuted
                    font.pixelSize: Theme.textXs
                    wrapMode: Text.WordWrap
                }
            }
        }
    }
}
