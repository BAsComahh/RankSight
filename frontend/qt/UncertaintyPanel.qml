import MatchTheme 1.0
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Rectangle {
    id: panel
    objectName: "liveUnitsPanel"
    required property var viewData
    required property string selectedUnit
    signal inspectRequested(string unitId)
    signal recoverRequested(string unitId)
    signal removeRequested(string unitId, int generation)
    signal restoreRequested(string unitId, int generation)
    readonly property int generation: viewData.generation
    property string confirmingUnit: ""
    property int confirmingGeneration: -1
    property bool removedOpen: false

    function cancelConfirmation() {
        if (confirmingUnit === "")
            return false
        confirmingUnit = ""
        confirmingGeneration = -1
        return true
    }

    onVisibleChanged: if (!visible) cancelConfirmation()
    onViewDataChanged: {
        if (confirmingUnit !== "" && !viewData.rowsA.concat(viewData.rowsB).some(row => row.unitId === confirmingUnit))
            cancelConfirmation()
    }
    onGenerationChanged: {
        cancelConfirmation()
        removedOpen = false
    }

    radius: Theme.radiusLg
    color: Theme.bgSurface
    border.color: Theme.border

    component Card: Rectangle {
        id: card
        HoverHandler { id: rowHover; blocking: false }
        required property var row
        readonly property bool removed: row.severity === "removed"
        readonly property bool danger: row.severity === "danger"
        readonly property bool warning: row.severity === "warning"
        readonly property bool selected: !removed && panel.selectedUnit === row.unitId
        readonly property bool highlighted: !removed && (inspect.hovered || inspect.visualFocus)
        readonly property bool confirming: panel.confirmingGeneration === panel.generation
                                           && panel.confirmingUnit === row.unitId
        readonly property color sideColor: row.side === "B" ? Theme.sideB : Theme.sideA
        readonly property color sideSoft: row.side === "B" ? Theme.sideBSoft : Theme.sideASoft
        objectName: "liveUnit_" + row.unitId
        width: parent.width
        height: contents.implicitHeight + 6
        radius: Theme.radiusSm
        color: highlighted ? (danger || warning || selected ? Theme.bgHover : sideSoft)
               : danger ? Theme.dangerSoft : warning ? Theme.warningSoft
               : selected ? Theme.accentSoft : Theme.bgSubtle
        border.width: selected ? 2 : 1
        border.color: selected ? Theme.selection : highlighted ? sideColor
                      : danger ? Theme.dangerBorder : warning ? Theme.warningBorder : Theme.border
        clip: true

        Rectangle {
            x: 2
            y: 5
            width: 3
            height: parent.height - 10
            radius: 1.5
            color: card.removed ? Theme.borderStrong : card.selected ? Theme.selection : card.sideColor
        }

        ColumnLayout {
            id: contents
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.leftMargin: 9
            anchors.rightMargin: 4
            anchors.topMargin: 3
            spacing: 3

            RowLayout {
                Layout.fillWidth: true
                spacing: 2

                AbstractButton {
                    id: inspect
                    objectName: "inspect_" + card.row.unitId
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                    enabled: !card.removed
                    hoverEnabled: true
                    focusPolicy: Qt.TabFocus
                    implicitHeight: 26
                    Accessible.name: card.row.unitId + " " + card.row.name
                    onClicked: panel.inspectRequested(card.row.unitId)
                    contentItem: Column {
                        id: label
                        spacing: 0
                        Text {
                            width: parent.width
                            height: 13
                            verticalAlignment: Text.AlignVCenter
                            text: card.row.unitId
                            textFormat: Text.PlainText
                            elide: Text.ElideRight
                            color: card.removed ? Theme.inkMuted : card.selected ? Theme.selection : Theme.ink
                            font.family: Theme.fontMono
                            font.pixelSize: Theme.textXs
                            font.weight: Font.DemiBold
                        }
                        Text {
                            visible: card.row.name.length > 0
                            width: parent.width
                            height: 13
                            verticalAlignment: Text.AlignVCenter
                            text: card.row.name
                            textFormat: Text.PlainText
                            elide: Text.ElideRight
                            color: Theme.inkSecondary
                            font.family: Theme.fontBody
                            font.pixelSize: Theme.textXs
                        }
                    }
                    HoverHandler { enabled: inspect.enabled; cursorShape: Qt.PointingHandCursor }
                    ConsoleToolTip {
                        host: inspect
                        showing: inspect.enabled && inspect.hovered
                        delay: 450
                        text: [card.row.unitId + (card.row.name ? " · " + card.row.name : ""),
                               card.row.statusText, card.row.details].filter(Boolean).join("\n")
                    }
                }

                AbstractButton {
                    id: removeButton
                    objectName: "remove_" + card.row.unitId
                    visible: !card.removed && !card.confirming && (rowHover.hovered || inspect.activeFocus || activeFocus || recover.activeFocus)
                    text: "×"
                    implicitWidth: 24
                    implicitHeight: 24
                    Layout.minimumWidth: 24
                    hoverEnabled: true
                    focusPolicy: Qt.TabFocus
                    readonly property bool highlighted: hovered || visualFocus
                    Accessible.name: "Remove " + card.row.unitId
                    ConsoleToolTip { host: removeButton; showing: removeButton.hovered; delay: 450; text: removeButton.Accessible.name }
                    HoverHandler { cursorShape: Qt.PointingHandCursor }
                    background: Rectangle {
                        radius: Theme.radiusSm
                        color: removeButton.down ? Theme.danger : removeButton.highlighted ? Theme.dangerSoft : "transparent"
                        border.color: removeButton.highlighted ? Theme.dangerText : "transparent"
                    }
                    contentItem: Text {
                        text: removeButton.text
                        font.family: Theme.fontBody
                        font.pixelSize: 18
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                        color: removeButton.down ? Theme.dangerInk : removeButton.highlighted ? Theme.dangerText : Theme.inkSecondary
                    }
                    onClicked: {
                        panel.confirmingGeneration = panel.generation
                        panel.confirmingUnit = card.row.unitId
                    }
                }

                ConsoleButton {
                    objectName: "restore_" + card.row.unitId
                    visible: card.removed
                    text: "Restore"
                    variant: "subtle"
                    implicitHeight: 22
                    padding: 0
                    leftPadding: 6
                    rightPadding: 6
                    focusPolicy: Qt.TabFocus
                    onClicked: panel.restoreRequested(card.row.unitId, panel.generation)
                }
            }

            Text {
                Layout.fillWidth: true
                visible: !card.removed && card.row.statusText !== "Tracking"
                text: card.row.statusText
                font.pixelSize: Theme.textXs
                wrapMode: Text.Wrap
                color: card.danger ? Theme.dangerText : card.warning ? Theme.warning : Theme.inkSecondary
            }

            ConsoleButton {
                id: recover
                objectName: "recover_" + card.row.unitId
                Layout.fillWidth: true
                visible: card.row.canRecover && !card.confirming
                text: "Recover"
                variant: "subtle"
                implicitHeight: 22
                padding: 0
                leftPadding: 0
                rightPadding: 0
                focusPolicy: Qt.TabFocus
                onClicked: panel.recoverRequested(card.row.unitId)
            }

            RowLayout {
                Layout.fillWidth: true
                visible: !card.removed && card.confirming
                spacing: 3
                ConsoleButton {
                    objectName: "cancelRemove_" + card.row.unitId
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                    text: "Cancel"
                    variant: "subtle"
                    implicitHeight: 22
                    padding: 0
                    leftPadding: 0
                    rightPadding: 0
                    focusPolicy: Qt.TabFocus
                    onClicked: panel.cancelConfirmation()
                }
                ConsoleButton {
                    objectName: "confirmRemove_" + card.row.unitId
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                    text: "Confirm"
                    variant: "danger"
                    implicitHeight: 22
                    padding: 0
                    leftPadding: 0
                    rightPadding: 0
                    focusPolicy: Qt.TabFocus
                    onClicked: {
                        if (!card.confirming) return
                        const generation = panel.confirmingGeneration
                        panel.cancelConfirmation()
                        panel.removeRequested(card.row.unitId, generation)
                    }
                }
            }
        }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 12
        spacing: 8

        RowLayout {
            Layout.fillWidth: true
            Text {
                text: "Live Units"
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
                color: Theme.bgTrack
                Text {
                    id: countBadge
                    anchors.centerIn: parent
                    text: String(panel.viewData.totalCount)
                    color: Theme.inkSecondary
                    font.family: Theme.fontMono
                    font.pixelSize: Theme.textXs
                    font.weight: Font.DemiBold
                }
            }
        }

        ScrollView {
            id: rosterScroll
            objectName: "liveUnitsScroll"
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            contentWidth: availableWidth
            ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
            ScrollBar.vertical.policy: ScrollBar.AsNeeded
            readonly property real scrollInset: ScrollBar.vertical.size < 1 ? ScrollBar.vertical.width + 4 : 0

            Column {
                width: rosterScroll.availableWidth - rosterScroll.scrollInset
                spacing: 6

                RowLayout {
                    width: parent.width
                    spacing: 6

                    Repeater {
                        model: ["A", "B"]
                        Column {
                            id: group
                            required property string modelData
                            readonly property var rows: modelData === "A" ? panel.viewData.rowsA : panel.viewData.rowsB
                            readonly property color sideColor: modelData === "A" ? Theme.sideA : Theme.sideB
                            readonly property color sideSoft: modelData === "A" ? Theme.sideASoft : Theme.sideBSoft
                            visible: rows.length > 0
                            Layout.fillWidth: true
                            Layout.preferredWidth: 1
                            Layout.minimumWidth: 0
                            Layout.alignment: Qt.AlignTop
                            spacing: 3

                            RowLayout {
                                width: parent.width
                                spacing: 5
                                Rectangle {
                                    implicitWidth: listLabel.implicitWidth + 16
                                    implicitHeight: 18
                                    radius: height / 2
                                    color: group.sideSoft
                                    border.color: group.sideColor
                                    Text {
                                        id: listLabel
                                        anchors.centerIn: parent
                                        text: "List " + group.modelData
                                        color: group.sideColor
                                        font.family: Theme.fontBody
                                        font.pixelSize: Theme.textXs
                                        font.weight: Font.DemiBold
                                    }
                                }
                                Item { Layout.fillWidth: true }
                                Text {
                                    text: String(group.rows.length)
                                    color: Theme.inkMuted
                                    font.family: Theme.fontMono
                                    font.pixelSize: Theme.textXs
                                }
                            }

                            Repeater {
                                model: group.rows
                                delegate: Card {
                                    required property var modelData
                                    row: modelData
                                }
                            }
                        }
                    }
                }

                ConsoleButton {
                    objectName: "removedUnitsToggle"
                    visible: panel.viewData.removedCount > 0
                    width: parent.width
                    text: (panel.removedOpen ? "▾  " : "▸  ") + "Removed (" + panel.viewData.removedCount + ")"
                    variant: "subtle"
                    implicitHeight: 28
                    focusPolicy: Qt.TabFocus
                    onClicked: panel.removedOpen = !panel.removedOpen
                }

                Repeater {
                    model: panel.removedOpen ? panel.viewData.removedRows : []
                    delegate: Card {
                        required property var modelData
                        row: modelData
                    }
                }
            }
        }
    }
}
