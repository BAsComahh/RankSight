import MatchTheme 1.0
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: hud
    required property var viewData
    property bool offline: false
    property bool canRecover: false
    property rect imageRect: Qt.rect(0, 0, width, height)
    visible: viewData.selected

    readonly property real menuWidth: ui.hudMenu.menuWidth
    readonly property real menuHeight: ui.hudMenu.menuHeight
    readonly property real arcCx: ui.hudMenu.arcCx
    readonly property real arcCy: ui.hudMenu.arcCy
    readonly property real arcRx: ui.hudMenu.arcRx
    readonly property real arcRy: ui.hudMenu.arcRy

    readonly property real topExtent: arcCy
    readonly property real bottomExtent: menuHeight - arcCy
    readonly property real rightExtent: menuWidth - arcCx
    readonly property real anchorPixelX: imageRect.x + viewData.anchorX * imageRect.width
    readonly property real anchorPixelY: imageRect.y + viewData.anchorY * imageRect.height
    readonly property real menuScale: Math.max(0, Math.min(1, (width - 24) / menuWidth, (height - 24) / (topExtent + bottomExtent)))
    readonly property real cx: Math.max(12, Math.min(width - rightExtent * menuScale - 12, anchorPixelX))
    readonly property real cy: Math.max(topExtent * menuScale + 12, Math.min(height - bottomExtent * menuScale - 12, anchorPixelY))

    readonly property real cardNormX: viewData.cardX !== undefined ? viewData.cardX : 0.35
    readonly property real cardNormY: viewData.cardY !== undefined ? viewData.cardY : 0.5
    readonly property real targetCardX: Math.max(8, Math.min(Math.max(8, width - brief.width * menuScale - 8),
        imageRect.x + cardNormX * imageRect.width - brief.width * menuScale * 0.5))
    readonly property real targetCardY: Math.max(8, Math.min(Math.max(8, height - brief.height * menuScale - 8),
        imageRect.y + cardNormY * imageRect.height - brief.height * menuScale * 0.5))

    readonly property string sideKey: viewData.side || ""
    readonly property color sideColor: sideKey === "A" ? Theme.sideA : sideKey === "B" ? Theme.sideB : Theme.accent

    onTargetCardXChanged: if (brief.visible && !brief.dragging) brief.x = targetCardX
    onTargetCardYChanged: if (brief.visible && !brief.dragging) brief.y = targetCardY
    Component.onCompleted: {
        brief.x = targetCardX
        brief.y = targetCardY
    }

    Connections {
        target: Theme
        function onDarkChanged() { leader.requestPaint() }
    }

    onViewDataChanged: leader.requestPaint()
    onWidthChanged: leader.requestPaint()
    onHeightChanged: leader.requestPaint()
    onImageRectChanged: leader.requestPaint()
    onVisibleChanged: leader.requestPaint()

    Canvas {
        id: leader
        objectName: "unitLeader"
        visible: brief.visible
        anchors.fill: parent
        antialiasing: true
        onPaint: {
            const ctx = getContext("2d")
            ctx.clearRect(0, 0, width, height)
            if (!hud.visible) return

            const accentStroke = String(Theme.overlaySelection)
            const haloStroke = "rgba(9, 14, 19, 0.90)"

            if (brief.visible && hud.viewData.hasPosition) {
                const unitX = hud.imageRect.x + hud.viewData.centerX * hud.imageRect.width
                const unitY = hud.imageRect.y + hud.viewData.centerY * hud.imageRect.height
                const bx0 = brief.x
                const by0 = brief.y
                const bx1 = brief.x + brief.width * hud.menuScale
                const by1 = brief.y + brief.height * hud.menuScale
                const edgeX = Math.max(bx0, Math.min(bx1, unitX))
                const edgeY = Math.max(by0, Math.min(by1, unitY))

                ctx.save()
                ctx.lineCap = "round"
                ctx.beginPath()
                ctx.moveTo(edgeX, edgeY)
                ctx.lineTo(unitX, unitY)
                ctx.strokeStyle = haloStroke
                ctx.lineWidth = 4.4
                ctx.stroke()

                ctx.strokeStyle = accentStroke
                ctx.lineWidth = 2.0
                ctx.stroke()

                // Small anchor pip on the card border so the card-to-unit link reads at a glance
                ctx.beginPath()
                ctx.arc(edgeX, edgeY, 3.0, 0, Math.PI * 2)
                ctx.fillStyle = accentStroke
                ctx.fill()
                ctx.lineWidth = 1.5
                ctx.strokeStyle = "#090e13"
                ctx.stroke()

                // Target anchor dot on the unit center
                ctx.beginPath()
                ctx.arc(unitX, unitY, 4.6, 0, Math.PI * 2)
                ctx.fillStyle = accentStroke
                ctx.fill()
                ctx.lineWidth = 2.0
                ctx.strokeStyle = "#090e13"
                ctx.stroke()
                ctx.restore()
            }

            if (hud.viewData.tool === "select") {
                ctx.save()
                ctx.translate(hud.cx, hud.cy)
                ctx.scale(hud.menuScale, hud.menuScale * (hud.arcRy / hud.arcRx))
                ctx.lineCap = "round"

                // Primary query arc (-62 deg to +26 deg) in amber selection tone
                ctx.beginPath()
                ctx.arc(0, 0, hud.arcRx, -62 * Math.PI / 180, 26 * Math.PI / 180)
                ctx.strokeStyle = "rgba(9, 14, 19, 0.72)"
                ctx.lineWidth = 3.8
                ctx.stroke()
                ctx.strokeStyle = "rgba(255, 201, 77, 0.78)"
                ctx.lineWidth = 1.6
                ctx.stroke()

                // Lower dashed branch (+30 deg to +60 deg) leading to Correct (subtle weight)
                ctx.setLineDash([4, 4])
                ctx.beginPath()
                ctx.arc(0, 0, hud.arcRx, 30 * Math.PI / 180, 60 * Math.PI / 180)
                ctx.strokeStyle = "rgba(9, 14, 19, 0.52)"
                ctx.lineWidth = 2.6
                ctx.stroke()
                ctx.strokeStyle = "rgba(224, 72, 86, 0.58)"
                ctx.lineWidth = 1.3
                ctx.stroke()
                ctx.restore()
            }
        }
    }

    Item {
        id: ghost
        objectName: "movePreviewOverlay"
        z: 1.5
        x: hud.imageRect.x
        y: hud.imageRect.y
        width: hud.imageRect.width
        height: hud.imageRect.height
        readonly property var dataSet: ui.movePreview
        visible: hud.viewData.tool === "move" && !!dataSet.corners
        onDataSetChanged: ghostCanvas.requestPaint()
        onVisibleChanged: if (visible) ghostCanvas.requestPaint()

        Canvas {
            id: ghostCanvas
            anchors.fill: parent
            antialiasing: true
            onWidthChanged: requestPaint()
            onHeightChanged: requestPaint()
            onPaint: {
                const ctx = getContext("2d")
                ctx.clearRect(0, 0, width, height)
                if (!ghost.visible) return
                const m = ghost.dataSet
                ctx.lineCap = "round"
                ctx.lineJoin = "round"
                function trace(points, color, weight, closed) {
                    ctx.beginPath()
                    ctx.moveTo(points[0][0] * width, points[0][1] * height)
                    for (let i = 1; i < points.length; ++i)
                        ctx.lineTo(points[i][0] * width, points[i][1] * height)
                    if (closed) {
                        ctx.closePath()
                        ctx.fillStyle = "rgba(255,183,54,0.38)"
                        ctx.fill()
                    }
                    ctx.lineWidth = weight + 3
                    ctx.strokeStyle = "#131d26"
                    ctx.stroke()
                    ctx.lineWidth = weight
                    ctx.strokeStyle = color
                    ctx.stroke()
                }
                trace(m.path, "#fff5cb", 2, false)
                for (const i of m.pivots) {
                    const p = m.path[i]
                    ctx.beginPath()
                    ctx.arc(p[0] * width, p[1] * height, 4, 0, Math.PI * 2)
                    ctx.fillStyle = "#ffca57"
                    ctx.fill()
                    ctx.lineWidth = 2
                    ctx.strokeStyle = "#131d26"
                    ctx.stroke()
                }
                trace(m.corners, "#ffc24c", 2, true)
                trace(m.front, "#fff7c2", 3.5, false)
                trace(m.direction, "#fff7c2", 2.5, false)
                const a = m.direction[0], b = m.direction[1]
                const angle = Math.atan2((b[1]-a[1])*height, (b[0]-a[0])*width)
                function wing(theta) {
                    return [b[0]-6*Math.cos(theta)/width, b[1]-6*Math.sin(theta)/height]
                }
                trace([wing(angle-0.6), b, wing(angle+0.6)], "#fff7c2", 2, false)
            }
        }
        Rectangle {
            readonly property real cx: ghost.visible ? ghost.dataSet.center[0] * ghost.width : 0
            readonly property real trayTop: ghost.visible ? Math.min(...ghost.dataSet.corners.map(p => p[1])) * ghost.height : 0
            readonly property real trayBottom: ghost.visible ? Math.max(...ghost.dataSet.corners.map(p => p[1])) * ghost.height : 0
            width: Math.min(ghost.width, ghostLabel.implicitWidth + 22)
            height: 25
            // Place the label on the side opposite the witness path.
            readonly property bool below: ghost.visible && ghost.dataSet.center[1] > ghost.dataSet.path[0][1]
            readonly property bool alignRight: ghost.visible && ghost.dataSet.center[0] > ghost.dataSet.path[0][0]
            x: Math.max(0, Math.min(ghost.width - width, cx - width * (alignRight ? 0.2 : 0.8)))
            y: (below && trayBottom + height + 9 <= ghost.height) || trayTop < height + 9
               ? Math.min(ghost.height - height, trayBottom + 9) : trayTop - height - 9
            radius: height/2
            color: "#f0121b23"
            border.color: "#ffd083"
            Text {
                id: ghostLabel
                anchors.centerIn: parent
                text: ghost.dataSet.label || ""
                color: "#ffe7ae"
                font.pixelSize: 12
                font.family: Theme.fontBody
                font.weight: Font.DemiBold
            }
        }
    }

    Repeater {
        // Keep delegates alive across observations so a press retains its token.
        model: (hud.viewData.tool === "los" || hud.viewData.tool === "move") ? 4 : 0
        delegate: Rectangle {
            id: facingButton
            required property int index
            readonly property var arrow: (hud.viewData.facingArrows || [])[index]
            readonly property bool selected: !!arrow && arrow.selected
            objectName: "facingArrow_" + index
            visible: !!arrow
            z: 5
            width: 38
            height: 38
            radius: height / 2
            x: hud.imageRect.x + Math.max(2, Math.min(hud.imageRect.width - width - 2,
                (arrow ? arrow.x : 0.5) * hud.imageRect.width - width / 2))
            y: hud.imageRect.y + Math.max(2, Math.min(hud.imageRect.height - height - 2,
                (arrow ? arrow.y : 0.5) * hud.imageRect.height - height / 2))
            color: selected ? "#ffce68" : (facingHit.containsMouse ? "#334552" : "#e81b242e")
            border.width: facingHit.containsMouse || selected ? 2 : 1
            border.color: selected ? "#fff0bf" : (facingHit.containsMouse ? "#ffce68" : "#a9becd")

            Item {
                anchors.centerIn: parent
                width: 20
                height: 18
                rotation: facingButton.arrow ? facingButton.arrow.angleDeg : 0
                readonly property color stroke: facingButton.selected ? "#2a2016" : "#fbfcff"
                Rectangle { x: 1; y: 7.5; width: 17; height: 3; radius: 1.5; color: parent.stroke }
                Rectangle { x: 9; y: 7.5; width: 11; height: 3; radius: 1.5; color: parent.stroke; transformOrigin: Item.Right; rotation: 45 }
                Rectangle { x: 9; y: 7.5; width: 11; height: 3; radius: 1.5; color: parent.stroke; transformOrigin: Item.Right; rotation: -45 }
            }

            MouseArea {
                id: facingHit
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                property string pressedToken: ""
                onPressed: {
                    pressedToken = facingButton.arrow ? facingButton.arrow.token : ""
                    if (pressedToken) ui.holdFacingToken(pressedToken)
                }
                function finishPress(activate) {
                    const token = pressedToken
                    pressedToken = ""
                    if (!token) return
                    if (activate) ui.selectFacing(token)
                    ui.releaseFacingToken(token)
                }
                onReleased: mouse => finishPress(contains(Qt.point(mouse.x, mouse.y)))
                onCanceled: finishPress(false)
            }
        }
    }

    FloatingHudCard {
        id: brief
        objectName: "unitInformation"
        visible: hud.viewData.tool !== "los" && hud.viewData.tool !== "move"
        width: 274
        height: information.implicitHeight + 20
        imageRect: hud.imageRect
        stripeColor: hud.sideColor
        scale: hud.menuScale
        activeBorderWidth: 1.5
        onVisibleChanged: {
            if (visible && !dragging) {
                x = hud.targetCardX
                y = hud.targetCardY
            }
            leader.requestPaint()
        }
        onXChanged: leader.requestPaint()
        onYChanged: leader.requestPaint()
        onHeightChanged: leader.requestPaint()
        onMoved: (x, y) => ui.moveUnitCard(x, y)

        ColumnLayout {
            id: information
            z: 1
            anchors.fill: parent
            anchors.leftMargin: 17
            anchors.rightMargin: 11
            anchors.topMargin: 10
            anchors.bottomMargin: 10
            spacing: 7

            RowLayout {
                Layout.fillWidth: true
                spacing: 6
                Text {
                    text: hud.viewData.unitId
                    color: Theme.ink
                    font.family: Theme.fontDisplay
                    font.pixelSize: Theme.textLg
                    font.weight: Font.DemiBold
                    elide: Text.ElideRight
                }
                Rectangle {
                    visible: (hud.viewData.pointsText || "").length > 0
                    implicitWidth: ptsTxt.implicitWidth + 10
                    implicitHeight: 19
                    radius: height / 2
                    color: Theme.bgTrack
                    border.color: Theme.border
                    Text {
                        id: ptsTxt
                        anchors.centerIn: parent
                        text: hud.viewData.pointsText || ""
                        color: Theme.inkSecondary
                        font.family: Theme.fontMono
                        font.pixelSize: Theme.textXs
                    }
                }
                Item { Layout.fillWidth: true }
                Button {
                    id: quickEdit
                    objectName: "hudInfoButton"
                    visible: !hud.offline
                    implicitWidth: editLabel.implicitWidth + 14
                    implicitHeight: 23
                    onClicked: flow.open("profile")
                    ToolTip.visible: hovered
                    ToolTip.text: "Open unit details and attribute editor in sidebar"
                    ToolTip.delay: 400
                    background: Rectangle {
                        radius: Theme.radiusSm
                        color: flow.state.profileOpen
                               ? Theme.accentSoft
                               : (quickEdit.hovered ? Theme.accentSoft : Theme.bgSubtle)
                        border.color: flow.state.profileOpen
                                      ? Theme.selection
                                      : (quickEdit.hovered ? Theme.selection : Theme.borderStrong)
                    }
                    contentItem: Text {
                        id: editLabel
                        text: "Info"
                        font.family: Theme.fontBody
                        font.pixelSize: Theme.textXs
                        font.weight: Font.DemiBold
                        color: (flow.state.profileOpen || quickEdit.hovered)
                               ? Theme.selection : Theme.inkSecondary
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                    }
                }
            }

            ColumnLayout {
                visible: (hud.viewData.name || "").length > 0 || (hud.viewData.classification || "").length > 0
                Layout.fillWidth: true
                spacing: 1
                Text {
                    visible: (hud.viewData.name || "").length > 0
                    text: hud.viewData.name || ""
                    color: Theme.ink
                    font.pixelSize: Theme.textSm
                    font.weight: Font.DemiBold
                    Layout.fillWidth: true
                    elide: Text.ElideRight
                }
                Text {
                    visible: (hud.viewData.classification || "").length > 0
                    text: hud.viewData.classification || ""
                    color: Theme.inkSecondary
                    font.pixelSize: Theme.textXs
                    Layout.fillWidth: true
                    elide: Text.ElideRight
                }
            }

            Flow {
                visible: (hud.viewData.statusTags || []).length > 0
                Layout.fillWidth: true
                spacing: 4
                Repeater {
                    model: hud.viewData.statusTags || []
                    Rectangle {
                        required property string modelData
                        implicitWidth: stTxt.implicitWidth + 10
                        implicitHeight: 18
                        radius: height / 2
                        color: modelData === "Wavering" ? Theme.dangerSoft : Theme.warningSoft
                        border.color: modelData === "Wavering" ? Theme.dangerBorder : Theme.warningBorder
                        Text {
                            id: stTxt
                            anchors.centerIn: parent
                            text: modelData
                            color: modelData === "Wavering" ? Theme.modeRecovery : Theme.warning
                            font.pixelSize: Theme.textXs
                            font.weight: Font.DemiBold
                        }
                    }
                }
            }

            // Kings of War army-list horizontal stat row (Sp Me Sh De US Att Ne Ht)
            StatStrip {
                Layout.fillWidth: true
                compact: true
                stats: hud.viewData.stats || []
            }

            Text {
                visible: (hud.viewData.rulesSummary || "").length > 0
                text: hud.viewData.rulesSummary || ""
                color: Theme.inkSecondary
                font.pixelSize: Theme.textXs
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                maximumLineCount: 2
                elide: Text.ElideRight
            }
        }
    }

    Item {
        id: menu
        x: hud.cx - hud.arcCx * hud.menuScale
        y: hud.cy - hud.arcCy * hud.menuScale
        width: hud.menuWidth
        height: hud.menuHeight
        scale: hud.menuScale
        transformOrigin: Item.TopLeft

        Repeater {
            model: [
                {tool: "distance", label: "Distance", key: "D", angle: -52},
                {tool: "los", label: "LOS", key: "L", angle: -17},
                {tool: "move", label: "Move", key: "V", angle: 17},
                {tool: "correct", label: "Correct", key: "", angle: 54}
            ]
            Item {
                id: slot
                required property var modelData
                required property int index
                readonly property real rad: modelData.angle * Math.PI / 180
                readonly property bool isCorrect: modelData.tool === "correct"
                visible: hud.viewData.tool === "select" && (!hud.offline || modelData.tool === "distance")
                         && (!isCorrect || hud.canRecover)
                width: isCorrect ? 94 : 114
                height: isCorrect ? 32 : 38
                x: hud.arcCx + hud.arcRx * Math.cos(rad) - width / 2
                y: hud.arcCy + hud.arcRy * Math.sin(rad) - height / 2

                Rectangle {
                    x: 0; y: slot.isCorrect ? 3 : 4
                    width: parent.width; height: parent.height
                    radius: height / 2
                    color: Theme.bgShadow
                }

                Button {
                    id: actionButton
                    objectName: "live_" + slot.modelData.tool
                    anchors.fill: parent
                    enabled: slot.isCorrect ? hud.viewData.selected : hud.viewData.canQuery
                    scale: enabled && down ? 0.97 : 1.0
                    Behavior on scale { NumberAnimation { duration: 70 } }
                    onClicked: slot.isCorrect ? flow.open("correct") : ui.liveTool(slot.modelData.tool)

                    ToolTip.visible: hovered && !slot.isCorrect && !enabled
                    ToolTip.text: hud.viewData.queryBlock || "Unavailable for geometry queries"
                    ToolTip.delay: 350

                    background: Rectangle {
                        radius: height / 2
                        color: {
                            if (slot.isCorrect) {
                                return actionButton.hovered ? Theme.dangerSoft : Theme.bgGlass
                            }
                            return actionButton.hovered ? Theme.bgGlassHover : Theme.bgGlass
                        }
                        border.width: 1
                        border.color: {
                            if (slot.isCorrect) {
                                return actionButton.hovered ? Theme.danger : Theme.dangerBorder
                            }
                            return actionButton.hovered ? Theme.selection : Theme.borderGlass
                        }
                        opacity: actionButton.enabled ? 1 : 0.45
                    }

                    contentItem: RowLayout {
                        spacing: 6
                        Text {
                            text: slot.modelData.label
                            color: slot.isCorrect
                                   ? Theme.modeRecovery
                                   : (actionButton.hovered ? Theme.selection : Theme.ink)
                            font.family: Theme.fontBody
                            font.pixelSize: slot.isCorrect ? Theme.textSm : Theme.textMd
                            font.weight: Font.Medium
                            Layout.fillWidth: true
                            horizontalAlignment: slot.modelData.key ? Text.AlignLeft : Text.AlignHCenter
                            opacity: actionButton.enabled ? 1 : 0.45
                        }
                        Rectangle {
                            visible: slot.modelData.key.length > 0
                            implicitWidth: kbdText.implicitWidth + 8
                            implicitHeight: 18
                            radius: Theme.radiusXs
                            color: actionButton.hovered ? Theme.accentSoft : Theme.keycapBg
                            border.color: actionButton.hovered ? Theme.accentBorder : Theme.keycapBorder
                            opacity: actionButton.enabled ? 1 : 0.45
                            Text {
                                id: kbdText
                                anchors.centerIn: parent
                                text: slot.modelData.key
                                color: actionButton.hovered ? Theme.selection : Theme.inkMuted
                                font.family: Theme.fontMono
                                font.pixelSize: Theme.textXs
                                font.weight: Font.DemiBold
                            }
                        }
                    }
                }
            }
        }
    }
}
