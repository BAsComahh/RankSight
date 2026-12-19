import MatchTheme 1.0
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Rectangle {
    id: panel
    objectName: "liveConsole"
    required property var viewData
    readonly property bool move: viewData.tool === "move"
    readonly property bool slim: move || viewData.tool === "los" || viewData.tool === "distance"
    readonly property bool detailsOpen: detailsPopup.visible
    readonly property var currentDetails: {
        const data = viewData
        const query = data.query
        const order = move ? ui.moveOrders.find(o => o.id === data.order) : null
        return { tool: data.tool, order: data.order, queryEpoch: query.epoch, unit: data.unitId, target: data.targetId,
                 heading: (order ? "Move · " + order.label : query.title) + " · " + data.unitId + (data.targetId ? " → " + data.targetId : ""),
                 status: query.status || "waiting", observed: query.observed,
                 text: [query.metric, query.reason, ...query.warnings].filter(Boolean).join("\n") }
    }
    readonly property string detailText: slim ? currentDetails.text : ""
    readonly property bool hasDetails: slim && (viewData.query.warnings.length > 0
        || (viewData.query.reason && queryStatus !== "waiting") || detailText.indexOf("\n") >= 0)
    readonly property string refreshWarning: viewData.refreshNote
        ? "Refresh failed · @" + viewData.query.observed + " · " + viewData.refreshNote : ""
    readonly property string preview: {
        if (!slim || !detailText) return refreshWarning
        const lines = detailText.split("\n")
        const heading = refreshWarning || "Observed " + viewData.query.observed
        if (lines.length <= 3 && lines.every(line => line.length <= 62))
            return heading + "\n" + detailText
        const first = lines[0].length > 58 ? lines[0].slice(0, 57) + "…" : lines[0]
        const count = viewData.query.warnings.length
        return [heading + (count ? " · " + count + (count === 1 ? " warning" : " warnings") : ""),
                first, hasDetails ? "Click Details for full list" : ""].filter(Boolean).join("\n")
    }
    onCurrentDetailsChanged: if (detailsOpen) detailsPopup.refresh(currentDetails)
    onVisibleChanged: if (!visible) detailsPopup.close()

    readonly property string queryStatus: currentDetails.status
    readonly property bool compact: width < 620
    color: Theme.canvasGlass
    radius: Theme.radiusLg
    border.color: Theme.canvasGlassBorder
    clip: true
    implicitHeight: bar.implicitHeight

    MouseArea {
        anchors.fill: parent
        acceptedButtons: Qt.AllButtons
        hoverEnabled: true
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        Rectangle {
            id: bar
            Layout.fillWidth: true
            implicitHeight: panel.slim ? 40 : Math.max(40, captionRow.implicitHeight + 14)
            color: "transparent"

            RowLayout {
                id: captionRow
                anchors.fill: parent
                anchors.leftMargin: panel.compact ? 8 : 14
                anchors.rightMargin: panel.compact ? 8 : 12
                spacing: panel.compact ? 4 : 10

                Rectangle {
                    width: 8; height: 8; radius: 4
                    color: {
                        if (panel.viewData.selected && !panel.viewData.canQuery) return Theme.canvasWarning
                        if (panel.viewData.tool !== "select") return Theme.canvasGlassInkSecondary
                        if (panel.viewData.selected) return Theme.modeLiveDot
                        return Theme.canvasGlassBorder
                    }
                }

                Text {
                    id: caption
                    objectName: "liveConsoleCaption"
                    text: panel.refreshWarning || panel.viewData.caption
                          + (panel.viewData.tool === "distance" && panel.viewData.query.reason ? " · " + panel.viewData.query.reason
                             : !panel.slim && panel.viewData.selected && !panel.viewData.canQuery
                               ? " · " + panel.viewData.queryBlock : "")
                    color: panel.refreshWarning || (panel.viewData.selected && !panel.viewData.canQuery)
                           || (panel.viewData.tool === "los" && panel.queryStatus !== "ok" && panel.queryStatus !== "waiting")
                           ? Theme.canvasWarning : Theme.canvasGlassInkSecondary
                    font.family: Theme.fontBody
                    font.pixelSize: Theme.textSm
                    textFormat: Text.PlainText
                    Layout.minimumWidth: 0
                    maximumLineCount: 1
                    wrapMode: panel.slim ? Text.NoWrap : Text.WordWrap
                    elide: Text.ElideRight
                    Layout.fillWidth: true

                    HoverHandler { id: captionHover }
                    Accessible.name: panel.preview
                    ConsoleToolTip {
                        objectName: "liveQueryTooltip"
                        host: caption
                        showing: captionHover.hovered && !panel.detailsOpen
                        delay: 450
                        maximumWidth: Math.min(panel.width - 24, 460)
                        canvasStyle: true
                        text: panel.preview
                    }
                }

                ConsoleButton {
                    canvasStyle: true
                    objectName: "sandboxFacing"
                    text: "Facing"
                    tooltipText: "Choose a different front edge"
                    visible: panel.move && Boolean(panel.viewData.canChangeFacing)
                    implicitHeight: 28
                    variant: "subtle"
                    onClicked: ui.chooseSandboxFacing()
                }
                ConsoleComboBox {
                    canvasStyle: true
                    objectName: "moveOrderCombo"
                    visible: panel.move
                    Layout.preferredWidth: panel.compact ? 126 : 150
                    implicitHeight: 28
                    openUpward: true
                    model: ui.moveOrders.map(o => o.label)
                    currentIndex: ui.moveOrders.findIndex(o => o.id === panel.viewData.order)
                    onActivated: index => ui.moveOrder(ui.moveOrders[index].id)
                }
                ConsoleButton {
                    canvasStyle: true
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
                    canvasStyle: true
                    objectName: "refreshQuery"
                    leftPadding: panel.compact ? 8 : 12
                    rightPadding: leftPadding
                    text: "Refresh"
                    implicitHeight: 28
                    variant: "subtle"
                    visible: Boolean(panel.viewData.canRefresh)
                    tooltipText: "Update to the latest live observation"
                    onClicked: ui.refreshQuery()
                }
                ConsoleButton {
                    canvasStyle: true
                    objectName: panel.move ? "doneMove" : panel.viewData.tool === "los" ? "doneLos" : "doneDistance"
                    text: "Done"
                    implicitHeight: 28
                    visible: panel.slim
                    onClicked: {
                        detailsPopup.close()
                        ui.doneTool()
                    }
                }
                ConsoleButton {
                    canvasStyle: true
                    objectName: "clearSelection"
                    text: panel.compact ? "Clear" : "Clear selection"
                    Accessible.name: "Clear selection"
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
    }

    Popup {
        id: detailsPopup
        objectName: "liveQueryDetails"
        property var snapshot: null
        function refresh(next) {
            if (snapshot && (snapshot.tool !== next.tool || snapshot.unit !== next.unit
                             || snapshot.target !== next.target || snapshot.order !== next.order
                             || snapshot.queryEpoch !== next.queryEpoch)) {
                snapshot = null
                detailScroll.contentItem.contentY = 0
                if (!panel.slim) {
                    close()
                    return
                }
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
        x: Math.max(-detailsButton.x, detailsButton.width - width)
        y: -height - 10
        width: Math.min(480, panel.width - 24)
        height: Math.min(280, panel.Window.height * 0.45, 66 + explanation.implicitHeight)
        margins: 8
        padding: 12
        focus: true
        closePolicy: telestration.drawing ? Popup.NoAutoClose : Popup.CloseOnEscape | Popup.CloseOnPressOutsideParent
        onOpened: {
            detailScroll.contentItem.contentY = 0
            explanation.forceActiveFocus()
        }
        background: Rectangle {
            color: Theme.canvasGlass
            border.color: Theme.canvasGlassBorder
            radius: Theme.radiusMd
        }
        contentItem: ColumnLayout {
            spacing: 8
            RowLayout {
                Layout.fillWidth: true
                Text {
                    text: detailsPopup.snapshot ? detailsPopup.snapshot.heading : ""
                    Layout.minimumWidth: 0
                    maximumLineCount: 1
                    textFormat: Text.PlainText
                    Layout.fillWidth: true
                    elide: Text.ElideRight
                    font.family: Theme.fontDisplay
                    font.pixelSize: Theme.textLg
                    font.weight: Font.DemiBold
                    color: Theme.canvasGlassInk
                }
                Text {
                    text: detailsPopup.snapshot ? "Observed " + detailsPopup.snapshot.observed : ""
                    font.family: Theme.fontMono
                    font.pixelSize: Theme.textXs
                    color: Theme.canvasGlassInkSecondary
                }
                ConsoleButton {
                    canvasStyle: true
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
            Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.canvasGlassDivider }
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
                    color: Theme.canvasGlassInkSecondary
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
