import MatchTheme 1.0
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Rectangle {
    id: panel
    objectName: "liveConsole"
    required property var viewData
    property real drawerHeight: 176
    readonly property bool drawerOpen: viewData.tool === "move"
    readonly property bool slim: viewData.tool === "los" || viewData.tool === "distance"
    readonly property bool detailsOpen: detailsPopup.visible
    readonly property var currentDetails: {
        const data = viewData
        const query = data.query
        return { tool: data.tool, unit: data.unitId, target: data.targetId,
                 heading: query.title + " · " + data.unitId + (data.targetId ? " → " + data.targetId : ""),
                 status: query.status || "waiting", observed: query.observed,
                 text: [query.metric, query.reason, ...query.warnings].filter(Boolean).join("\n") }
    }
    readonly property string detailText: slim ? currentDetails.text : ""
    readonly property bool hasDetails: slim && (viewData.query.warnings.length > 0
        || (viewData.query.reason && queryStatus !== "waiting") || detailText.indexOf("\n") >= 0)
    readonly property string preview: {
        if (!slim || !detailText) return ""
        const lines = detailText.split("\n")
        const time = "Observed " + viewData.query.observed
        if (lines.length <= 3 && lines.every(line => line.length <= 62))
            return time + "\n" + detailText
        const first = lines[0].length > 58 ? lines[0].slice(0, 57) + "…" : lines[0]
        const count = viewData.query.warnings.length
        return [time + (count ? " · " + count + (count === 1 ? " warning" : " warnings") : ""),
                first, hasDetails ? "Click Details for full list" : ""].filter(Boolean).join("\n")
    }
    onCurrentDetailsChanged: if (detailsOpen) detailsPopup.refresh(currentDetails)
    onVisibleChanged: if (!visible) detailsPopup.close()

    readonly property string queryStatus: currentDetails.status
    readonly property string queryHeading: currentDetails.heading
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
            implicitHeight: panel.slim ? 40 : Math.max(40, captionRow.implicitHeight + 14)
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
                    objectName: "liveConsoleCaption"
                    text: panel.viewData.caption
                          + (panel.viewData.tool === "distance" && panel.viewData.query.reason ? " · " + panel.viewData.query.reason
                             : panel.viewData.tool !== "los" && panel.viewData.selected && !panel.viewData.canQuery
                               ? " · " + panel.viewData.queryBlock : "")
                    color: (panel.viewData.selected && !panel.viewData.canQuery)
                           || (panel.viewData.tool === "los" && panel.queryStatus !== "ok" && panel.queryStatus !== "waiting")
                           ? Theme.warning : Theme.inkSecondary
                    font.pixelSize: Theme.textSm
                    textFormat: Text.PlainText
                    maximumLineCount: panel.slim ? 1 : 2147483647
                    wrapMode: panel.slim ? Text.NoWrap : Text.WordWrap
                    elide: panel.slim ? Text.ElideRight : Text.ElideNone
                    Layout.fillWidth: true

                    HoverHandler { id: captionHover }
                    ToolTip {
                        objectName: "liveQueryTooltip"
                        visible: captionHover.hovered && !panel.detailsOpen && text.length > 0
                        delay: 450
                        closePolicy: Popup.NoAutoClose
                        width: Math.min(implicitWidth, panel.width - 24, 460)
                        x: (caption.width - width) / 2
                        text: panel.preview
                        contentItem: Text {
                            text: panel.preview
                            textFormat: Text.PlainText
                            font.family: Theme.fontBody
                            font.pixelSize: Theme.textSm
                            color: Theme.ink
                            maximumLineCount: 4
                            elide: Text.ElideRight
                        }
                        background: Rectangle {
                            color: Theme.bgElevated
                            border.color: Theme.borderStrong
                            radius: Theme.radiusSm
                        }
                    }
                }

                ConsoleButton {
                    id: detailsButton
                    objectName: "losDetailsButton"
                    text: "Details"
                    implicitHeight: 28
                    variant: "subtle"
                    active: panel.detailsOpen
                    visible: panel.hasDetails || active
                    onClicked: panel.detailsOpen ? detailsPopup.close() : detailsPopup.open()
                }
                ConsoleButton {
                    objectName: panel.viewData.tool === "los" ? "doneLos" : "doneDistance"
                    text: "Done"
                    implicitHeight: 28
                    visible: panel.slim
                    onClicked: {
                        detailsPopup.close()
                        ui.doneTool()
                    }
                }
                ConsoleButton {
                    objectName: "clearSelection"
                    text: "Clear selection"
                    variant: "subtle"
                    implicitHeight: 28
                    visible: panel.viewData.selected
                    onClicked: {
                        detailsPopup.close()
                        ui.clearSelection()
                    }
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
                            text: panel.queryHeading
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

    Popup {
        id: detailsPopup
        objectName: "liveQueryDetails"
        property var snapshot: null
        function refresh(next) {
            if (snapshot && (snapshot.tool !== next.tool || snapshot.unit !== next.unit
                             || snapshot.target !== next.target)) {
                close()
                return
            }
            if (snapshot && next.status === "waiting" && snapshot.status !== "unavailable")
                return
            // Replacing TextArea.text also resets its Flickable to the top.
            const viewport = detailScroll.contentItem
            const offset = viewport.contentY
            snapshot = next
            if (offset > 0 && next.status !== "unavailable")
                viewport.contentY = Math.min(offset, Math.max(0, explanation.implicitHeight - detailScroll.availableHeight))
        }
        onAboutToShow: refresh(panel.currentDetails)
        onClosed: snapshot = null
        parent: detailsButton
        x: detailsButton.width - width
        y: -height - 10
        width: Math.min(480, panel.width - 24)
        height: Math.min(280, panel.Window.height * 0.45, 66 + explanation.implicitHeight)
        margins: 8
        padding: 12
        focus: true
        closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutsideParent
        onOpened: {
            detailScroll.contentItem.contentY = 0
            explanation.forceActiveFocus()
        }
        background: Rectangle {
            color: Theme.bgSurface
            border.color: Theme.borderStrong
            radius: Theme.radiusMd
        }
        contentItem: ColumnLayout {
            spacing: 8
            RowLayout {
                Layout.fillWidth: true
                Text {
                    text: detailsPopup.snapshot ? detailsPopup.snapshot.heading : ""
                    textFormat: Text.PlainText
                    Layout.fillWidth: true
                    elide: Text.ElideRight
                    font.family: Theme.fontDisplay
                    font.pixelSize: Theme.textLg
                    font.weight: Font.DemiBold
                    color: Theme.ink
                }
                Text {
                    text: detailsPopup.snapshot ? "Observed " + detailsPopup.snapshot.observed : ""
                    font.family: Theme.fontMono
                    font.pixelSize: Theme.textXs
                    color: Theme.inkSecondary
                }
                ConsoleButton {
                    iconKind: "close"
                    variant: "ghost"
                    implicitHeight: 24
                    implicitWidth: 24
                    padding: 0
                    leftPadding: 0
                    rightPadding: 0
                    Accessible.name: "Close details"
                    onClicked: detailsPopup.close()
                }
            }
            Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.border }
            ScrollView {
                id: detailScroll
                objectName: "liveQueryScroll"
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.minimumHeight: 0
                clip: true
                contentWidth: availableWidth
                ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
                ScrollBar.vertical.policy: ScrollBar.AsNeeded
                TextArea {
                    id: explanation
                    objectName: "liveQueryExplanation"
                    text: detailsPopup.snapshot ? detailsPopup.snapshot.text : ""
                    textFormat: TextEdit.PlainText
                    readOnly: true
                    selectByMouse: true
                    wrapMode: TextEdit.Wrap
                    color: Theme.inkSecondary
                    font.family: Theme.fontBody
                    font.pixelSize: Theme.textMd
                    padding: 0
                    rightPadding: detailScroll.effectiveScrollBarWidth + 4
                    background: null
                    Keys.onPressed: event => {
                        const page = detailScroll.availableHeight
                        const last = Math.max(0, detailScroll.contentHeight - page)
                        const viewport = detailScroll.contentItem
                        if (event.key === Qt.Key_PageDown)
                            viewport.contentY = Math.min(last, viewport.contentY + page)
                        else if (event.key === Qt.Key_PageUp)
                            viewport.contentY = Math.max(0, viewport.contentY - page)
                        else if (event.key === Qt.Key_End && event.modifiers === Qt.ControlModifier)
                            viewport.contentY = last
                        else if (event.key === Qt.Key_Home && event.modifiers === Qt.ControlModifier)
                            viewport.contentY = 0
                        else
                            return
                        event.accepted = true
                    }
                }
            }
        }
    }
}
