import MatchTheme 1.0
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Rectangle {
    id: panel
    objectName: "liveConsole"
    required property var viewData
    property real drawerHeight: 176
    readonly property bool drawerOpen: viewData.tool === "los" || viewData.tool === "move"

    readonly property string queryStatus: viewData.query.status || "waiting"
    readonly property color statusColor: {
        if (queryStatus === "ok" || queryStatus === "clear") return Theme.success
        if (queryStatus === "blocked" || queryStatus === "unavailable") return Theme.modeRecovery
        if (queryStatus === "uncertain") return Theme.warning
        return Theme.selection
    }
    readonly property color statusBg: {
        if (queryStatus === "ok" || queryStatus === "clear") return Theme.successSoft
        if (queryStatus === "blocked" || queryStatus === "unavailable") return Theme.dangerSoft
        if (queryStatus === "uncertain") return Theme.warningSoft
        return Theme.accentSoft
    }
    readonly property color statusBorder: {
        if (queryStatus === "ok" || queryStatus === "clear") return Theme.successBorder
        if (queryStatus === "blocked" || queryStatus === "unavailable") return Theme.dangerBorder
        if (queryStatus === "uncertain") return Theme.warningBorder
        return Theme.accentBorder
    }

    color: Theme.bgSurface
    radius: Theme.radiusLg
    border.color: Theme.border
    clip: true
    implicitHeight: bar.implicitHeight + (drawerOpen ? drawerHeight : 0)

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        Rectangle {
            id: bar
            Layout.fillWidth: true
            implicitHeight: Math.max(40, captionRow.implicitHeight + 14)
            color: Theme.bgSubtle

            RowLayout {
                id: captionRow
                anchors.fill: parent
                anchors.leftMargin: 14
                anchors.rightMargin: 12
                spacing: 10

                Rectangle {
                    width: 8; height: 8; radius: 4
                    color: {
                        if (panel.viewData.selected && !panel.viewData.canQuery) return Theme.warning
                        if (panel.viewData.tool !== "select") return Theme.selection
                        if (panel.viewData.selected) return Theme.modeLiveDot
                        return Theme.borderStrong
                    }
                }

                Text {
                    id: caption
                    text: panel.viewData.caption
                          + (panel.viewData.tool === "distance" && panel.viewData.query.reason ? " · " + panel.viewData.query.reason
                             : panel.viewData.selected && !panel.viewData.canQuery ? " · " + panel.viewData.queryBlock : "")
                    color: panel.viewData.selected && !panel.viewData.canQuery ? Theme.warning : Theme.inkSecondary
                    font.pixelSize: Theme.textSm
                    wrapMode: Text.WordWrap
                    Layout.fillWidth: true
                }

                ConsoleButton {
                    objectName: "doneDistance"
                    text: "Done"
                    implicitHeight: 28
                    visible: panel.viewData.tool === "distance"
                    onClicked: ui.doneTool()
                }
                ConsoleButton {
                    objectName: "clearSelection"
                    text: "Clear selection"
                    variant: "subtle"
                    implicitHeight: 28
                    visible: panel.viewData.selected
                    onClicked: ui.clearSelection()
                }
            }
        }

        Rectangle {
            visible: panel.drawerOpen
            Layout.fillWidth: true
            Layout.preferredHeight: panel.drawerHeight
            color: Theme.bgSurface

            Rectangle { width: parent.width; height: 1; color: Theme.border }
            Rectangle { width: 4; height: parent.height; color: panel.statusColor }

            ColumnLayout {
                anchors.fill: parent
                anchors.leftMargin: 16
                anchors.rightMargin: 14
                anchors.topMargin: 12
                anchors.bottomMargin: 12
                spacing: 8

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 10

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 8
                        Text {
                            text: panel.viewData.query.title + " · " + panel.viewData.unitId
                                  + (panel.viewData.targetId ? " → " + panel.viewData.targetId : "")
                            color: Theme.ink
                            font.family: Theme.fontDisplay
                            font.pixelSize: Theme.textLg
                            font.weight: Font.DemiBold
                            elide: Text.ElideRight
                        }
                        Rectangle {
                            implicitWidth: statusLabel.implicitWidth + 14
                            implicitHeight: 22
                            radius: height / 2
                            color: panel.statusBg
                            border.color: panel.statusBorder
                            Text {
                                id: statusLabel
                                anchors.centerIn: parent
                                text: panel.queryStatus.toUpperCase()
                                color: panel.statusColor
                                font.family: Theme.fontMono
                                font.pixelSize: Theme.textXs
                                font.weight: Font.DemiBold
                            }
                        }
                        Text {
                            text: "Observed " + panel.viewData.query.observed
                            color: Theme.inkMuted
                            font.family: Theme.fontMono
                            font.pixelSize: Theme.textXs
                        }
                        Item { Layout.fillWidth: true }
                    }

                    Text {
                        objectName: "queryMetric"
                        visible: panel.viewData.query.metric.length > 0
                        text: panel.viewData.query.metric
                        color: Theme.selection
                        font.family: Theme.fontDisplay
                        font.pixelSize: panel.width < 950 ? Theme.textLg : Theme.textXl
                        font.weight: Font.DemiBold
                    }

                    ConsoleButton {
                        objectName: "doneTool"
                        text: "Done"
                        implicitHeight: 30
                        onClicked: ui.doneTool()
                    }
                }

                Flow {
                    visible: panel.viewData.tool === "move"
                    Layout.fillWidth: true
                    spacing: 6
                    Repeater {
                        model: ui.moveOrders
                        ConsoleButton {
                            required property var modelData
                            objectName: "order_" + modelData.id
                            text: modelData.label
                            implicitHeight: 28
                            cornerRadius: Theme.radiusSm
                            primary: panel.viewData.order === modelData.id
                            onClicked: ui.moveOrder(modelData.id)
                        }
                    }
                }

                ScrollView {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
                    TextArea {
                        objectName: "queryExplanation"
                        text: panel.viewData.query.reason
                              + (panel.viewData.query.warnings.length ? "\n" + panel.viewData.query.warnings.join("\n") : "")
                        readOnly: true
                        selectByMouse: true
                        wrapMode: TextEdit.Wrap
                        color: Theme.inkSecondary
                        font.family: Theme.fontBody
                        font.pixelSize: Theme.textSm
                        padding: 0
                        background: null
                    }
                }
            }
        }
    }
}
