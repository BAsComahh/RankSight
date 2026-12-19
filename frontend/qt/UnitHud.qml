import MatchTheme 1.0
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: hud
    property bool sidebarOpen: true
    signal sidebarRequested()
    required property var viewData
    property bool whatIf: false
    property bool offline: false
    property bool canRecover: false
    property rect imageRect: Qt.rect(0, 0, width, height)
    visible: viewData.selected

    // Shift the four buttons together to preserve their spacing near the floating console.
    property real facingBottom: height
    readonly property real facingLift: (viewData.facingArrows || []).reduce((lift, arrow) =>
        Math.max(lift, imageRect.y + arrow.y * imageRect.height + facingSize / 2 - facingBottom), 0)

    // Facing controls paint above passive badges and own the entire press.
    readonly property real facingSize: 38
    function facingBounds(arrow) {
        const x = Math.max(2, Math.min(imageRect.width - facingSize - 2, arrow.x * imageRect.width - facingSize / 2))
        const y = Math.max(2, Math.min(imageRect.height - facingSize - 2, arrow.y * imageRect.height - facingSize / 2))
        return Qt.rect(x, y - facingLift, facingSize, facingSize)
    }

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
    // The sandbox supplies an anchor outside the handle disk. Fit the arc
    // into the remaining space on that side without moving it over the tray.
    readonly property bool menuLeft: whatIf && Boolean(viewData.menuLeft)
    readonly property real arcSign: menuLeft ? -1 : 1
    readonly property real arcRoom: menuLeft ? anchorPixelX : width - anchorPixelX
    readonly property real fitScale: Math.max(0, Math.min(1, (width - 24) / menuWidth,
        (height - 24) / (topExtent + bottomExtent), whatIf ? (arcRoom - 12) / rightExtent : 1,
        whatIf ? (width - 24) / (brief.width + rightExtent) : 1))
    readonly property real menuScale: {
        if (!autoSandbox || (menuLeft ? width - unitX : unitX) >= brief.width * fitScale + clearance + 8)
            return fitScale
        const room = Math.max(unitY, height - unitY) - clearance - 8
        return Math.min(fitScale, Math.max(0.5, room / Math.max(1, brief.height)))
    }
    readonly property real cx: {
        if (whatIf) {
            if (!stackSandbox) return anchorPixelX
            // Move the arc away from the card, never across the handle disk.
            const room = rightExtent * menuScale + 12
            return menuLeft ? Math.min(anchorPixelX, Math.max(room, targetCardX - 4))
                            : Math.max(anchorPixelX, Math.min(width - room, targetCardX + brief.width * menuScale + 4))
        }
        const limit = width - rightExtent * menuScale - 12
        const x = Math.max(12, Math.min(limit, anchorPixelX))
        const edge = targetCardX + brief.width * menuScale + 4
        // On narrow boards prefer moving the arc into the free column
        // over sending the card to the far edge of the letterbox.
        return targetCardX < x && x < edge && edge <= limit ? edge : x
    }
    readonly property real homeCy: Math.max(topExtent * menuScale + 12,
        Math.min(height - bottomExtent * menuScale - 12, anchorPixelY))

    // Share a row whenever possible. Stack locally above/below the handles
    // when the card does not fit between the unit and the near board edge.
    readonly property real unitX: imageRect.x + viewData.centerX * imageRect.width
    readonly property real unitY: imageRect.y + viewData.centerY * imageRect.height
    readonly property real clearance: (viewData.handleRadius || 0) + 6
    readonly property bool autoSandbox: whatIf && viewData.tool === "select" && !viewData.cardDragged
    readonly property bool stackSandbox: autoSandbox
        && (menuLeft ? width - unitX : unitX) < brief.width * menuScale + clearance + 8
    readonly property real cy: homeCy
    onCyChanged: leader.requestPaint()
    onCxChanged: leader.requestPaint()

    // Bounds in board-surface pixels for the final, font-measured badge pass.
    readonly property bool cardShown: brief.visible
    readonly property rect cardBounds: Qt.rect(brief.x - imageRect.x, brief.y - imageRect.y,
        brief.width * menuScale, brief.height * menuScale)
    readonly property rect arcBounds: Qt.rect(cx - imageRect.x - (menuLeft ? rightExtent * menuScale : 0),
        cy - imageRect.y - topExtent * menuScale, rightExtent * menuScale, menuHeight * menuScale)
    readonly property real cardNormX: viewData.cardX !== undefined ? viewData.cardX : 0.35
    readonly property real cardNormY: viewData.cardY !== undefined ? viewData.cardY : 0.5
    readonly property real targetCardX: {
        const w = brief.width * menuScale
        if (autoSandbox) {
            // Keep the card on the side opposite the menu, including near a corner.
            const x = stackSandbox ? (menuLeft ? unitX : unitX - w)
                                   : (menuLeft ? unitX + clearance : unitX - clearance - w)
            return Math.max(8, Math.min(width - w - 8, x))
        }
        return Math.max(8, Math.min(Math.max(8, width - brief.width * menuScale - 8),
            imageRect.x + cardNormX * imageRect.width - brief.width * menuScale * 0.5))
    }
    readonly property real homeCardY: Math.max(8, Math.min(Math.max(8, height - brief.height * menuScale - 8),
        imageRect.y + cardNormY * imageRect.height - brief.height * menuScale * 0.5))

    readonly property real targetCardY: {
        if (autoSandbox && !stackSandbox) {
            // A local horizontal site can use the solver's vertical offset,
            // bounded so a busy board cannot pull the leader across the stage.
            const h = brief.height * menuScale
            return Math.max(8, Math.min(height - h - 8, Math.max(unitY - h, Math.min(unitY, homeCardY))))
        }
        if (stackSandbox) {
            const h = brief.height * menuScale
            const above = unitY - clearance - h, below = unitY + clearance
            const preferAbove = homeCardY + h/2 < unitY
            if (above >= 8 && (preferAbove || below + h > height - 8)) return above
            if (below + h <= height - 8) return below
            // At extreme sizes, minimize overlap on the roomier side.
            return unitY > height/2 ? 8 : height - h - 8
        }
        if (whatIf || viewData.tool !== "select" || targetCardX + brief.width * menuScale <= cx
                || targetCardX >= cx + rightExtent * menuScale) return homeCardY
        const above = cy - (topExtent + brief.height) * menuScale - 4
        const below = cy + bottomExtent * menuScale + 4
        if (above >= 8 && homeCardY > above && homeCardY < below) return above
        if (below + brief.height * menuScale <= height - 8 && homeCardY > above && homeCardY < below) return below
        return homeCardY
    }

    readonly property string sideKey: viewData.side || ""
    readonly property color sideColor: sideKey === "A" ? Theme.sideA : sideKey === "B" ? Theme.sideB : Theme.canvasGlassInkMuted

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
        opacity: brief.opacity
        anchors.fill: parent
        antialiasing: true
        onPaint: {
            const ctx = getContext("2d")
            ctx.clearRect(0, 0, width, height)
            if (!hud.visible) return

            const accentStroke = String(Theme.overlaySelection)
            const haloStroke = String(Theme.overlayHalo)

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
                ctx.strokeStyle = String(Theme.overlayOutline)
                ctx.stroke()

                // Target anchor dot on the unit center
                ctx.beginPath()
                ctx.arc(unitX, unitY, 4.6, 0, Math.PI * 2)
                ctx.fillStyle = accentStroke
                ctx.fill()
                ctx.lineWidth = 2.0
                ctx.strokeStyle = String(Theme.overlayOutline)
                ctx.stroke()
                ctx.restore()
            }

            if (hud.viewData.tool === "select") {
                ctx.save()
                ctx.translate(hud.cx, hud.cy)
                ctx.scale(hud.arcSign * hud.menuScale, hud.menuScale * (hud.arcRy / hud.arcRx))
                ctx.lineCap = "round"

                // A continuous glass sector connects all four controls.
                const low = -62 * Math.PI / 180
                const high = (hud.whatIf || hud.canRecover ? 62 : 27) * Math.PI / 180
                ctx.beginPath()
                ctx.arc(0, 0, hud.arcRx + 18, low, high)
                ctx.arc(0, 0, hud.arcRx - 18, high, low, true)
                ctx.closePath()
                ctx.fillStyle = String(Theme.canvasShadow)
                ctx.fill()

                ctx.beginPath()
                ctx.arc(0, 0, hud.arcRx, low, high)
                ctx.strokeStyle = String(Theme.overlayOutline)
                ctx.lineWidth = 5
                ctx.stroke()
                ctx.strokeStyle = accentStroke
                ctx.globalAlpha = 0.90
                ctx.lineWidth = 2.5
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
                        ctx.fillStyle = String(Theme.movePreviewFill)
                        ctx.fill()
                    }
                    ctx.lineWidth = weight + 3
                    ctx.strokeStyle = String(Theme.overlayOutline)
                    ctx.stroke()
                    ctx.lineWidth = weight
                    ctx.strokeStyle = color
                    ctx.stroke()
                }
                trace(m.path, String(Theme.movePreviewLine), 2, false)
                for (const i of m.pivots) {
                    const p = m.path[i]
                    ctx.beginPath()
                    ctx.arc(p[0] * width, p[1] * height, 4, 0, Math.PI * 2)
                    ctx.fillStyle = String(Theme.movePreviewFront)
                    ctx.fill()
                    ctx.lineWidth = 2
                    ctx.strokeStyle = String(Theme.overlayOutline)
                    ctx.stroke()
                }
                trace(m.corners, String(Theme.movePreviewLine), 2, true)
                trace(m.front, String(Theme.movePreviewFront), 3.5, false)
                trace(m.direction, String(Theme.movePreviewFront), 2.5, false)
                const a = m.direction[0], b = m.direction[1]
                const angle = Math.atan2((b[1]-a[1])*height, (b[0]-a[0])*width)
                function wing(theta) {
                    return [b[0]-6*Math.cos(theta)/width, b[1]-6*Math.sin(theta)/height]
                }
                trace([wing(angle-0.6), b, wing(angle+0.6)], String(Theme.movePreviewFront), 2, false)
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
            color: Theme.canvasGlass
            border.color: Theme.canvasGlassBorder
            Text {
                id: ghostLabel
                anchors.centerIn: parent
                text: ghost.dataSet.label || ""
                color: Theme.canvasGlassInk
                font.pixelSize: Theme.textSm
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
            enabled: visible
            z: 5
            readonly property rect bounds: arrow ? hud.facingBounds(arrow) : Qt.rect(0, 0, 0, 0)
            width: hud.facingSize
            height: width
            radius: height / 2
            x: hud.imageRect.x + bounds.x
            y: hud.imageRect.y + bounds.y
            color: selected ? Theme.facingSelectedFill : (facingHit.containsMouse ? Theme.canvasGlassHover : Theme.facingFill)
            border.width: facingHit.containsMouse || selected ? 2 : 1
            border.color: selected || facingHit.containsMouse ? Theme.facingInk : Theme.canvasGlassInkMuted

            Item {
                anchors.centerIn: parent
                width: 20
                height: 18
                rotation: facingButton.arrow ? facingButton.arrow.angleDeg : 0
                readonly property color stroke: facingButton.selected ? Theme.facingSelectedInk : Theme.facingInk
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
        visible: hud.viewData.tool === "select" || (hud.viewData.tool === "distance" && !hud.viewData.query.showDistance)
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
                    color: Theme.canvasGlassInk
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
                    color: Theme.canvasGlassSubtle
                    Text {
                        id: ptsTxt
                        anchors.centerIn: parent
                        text: hud.viewData.pointsText || ""
                        color: Theme.canvasGlassInkSecondary
                        font.family: Theme.fontMono
                        font.pixelSize: Theme.textXs
                    }
                }
                Item { Layout.fillWidth: true }
                Button {
                    id: quickEdit
                    hoverEnabled: true
                    objectName: "hudInfoButton"
                    visible: !hud.offline && !hud.whatIf
                    implicitWidth: editLabel.implicitWidth + 14
                    implicitHeight: 23
                    onClicked: {
                        if (flow.state.profileOpen && !hud.sidebarOpen) hud.sidebarRequested()
                        else flow.open("profile")
                    }
                    Accessible.name: "Open unit details and attribute editor in sidebar"
                    ConsoleToolTip {
                        host: quickEdit
                        showing: quickEdit.hovered
                        text: quickEdit.Accessible.name
                        delay: 400
                        canvasStyle: true
                    }
                    background: Rectangle {
                        radius: Theme.radiusSm
                        color: flow.state.profileOpen ? Theme.canvasSelectionSoft
                               : quickEdit.hovered ? Theme.canvasGlassHover : Theme.canvasGlassSubtle
                        border.color: flow.state.profileOpen || quickEdit.visualFocus
                                      ? Theme.overlaySelection : Theme.canvasGlassBorder
                    }
                    contentItem: Text {
                        id: editLabel
                        text: "Info"
                        font.family: Theme.fontBody
                        font.pixelSize: Theme.textXs
                        font.weight: Font.DemiBold
                        color: flow.state.profileOpen
                               ? Theme.overlaySelection : Theme.canvasGlassInkSecondary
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
                    color: Theme.canvasGlassInk
                    font.pixelSize: Theme.textSm
                    font.weight: Font.DemiBold
                    Layout.fillWidth: true
                    elide: Text.ElideRight
                }
                Text {
                    visible: (hud.viewData.classification || "").length > 0
                    text: hud.viewData.classification || ""
                    color: Theme.canvasGlassInkSecondary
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
                        color: Theme.canvasGlassSubtle
                        Text {
                            id: stTxt
                            anchors.centerIn: parent
                            text: modelData
                            color: modelData === "Wavering" ? Theme.canvasDanger : Theme.canvasWarning
                            font.pixelSize: Theme.textXs
                            font.weight: Font.DemiBold
                        }
                    }
                }
            }

            // Kings of War army-list horizontal stat row (Sp Me Sh De US Att Ne Ht)
            StatStrip {
                Layout.fillWidth: true
                canvasStyle: true
                compact: true
                stats: hud.viewData.stats || []
            }

            Text {
                visible: (hud.viewData.rulesSummary || "").length > 0
                text: hud.viewData.rulesSummary || ""
                color: Theme.canvasGlassInkSecondary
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
        visible: hud.viewData.tool === "select"
        UiFade { target: menu }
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
                hud.whatIf ? {tool: "remove", label: "Remove", key: "", angle: 54}
                           : {tool: "correct", label: "Correct", key: "", angle: 54}
            ]
            Item {
                id: slot
                required property var modelData
                required property int index
                readonly property real rad: modelData.angle * Math.PI / 180
                readonly property bool isCorrect: modelData.tool === "correct" || modelData.tool === "remove"
                visible: (!hud.offline || modelData.tool === "distance")
                         && (!isCorrect || hud.whatIf || hud.canRecover)
                width: isCorrect && !hud.whatIf ? 94 : 114
                height: isCorrect && !hud.whatIf ? 32 : 38
                x: hud.arcCx + hud.arcSign * hud.arcRx * Math.cos(rad) - width / 2
                y: hud.arcCy + hud.arcRy * Math.sin(rad) - height / 2

                Rectangle {
                    x: 0; y: slot.isCorrect ? 3 : 4
                    width: parent.width; height: parent.height
                    radius: height / 2
                    color: Theme.canvasShadow
                }

                HoverHandler { id: disabledHover; blocking: false }
                ConsoleToolTip {
                    host: slot
                    showing: disabledHover.hovered && !slot.isCorrect && !actionButton.enabled
                    text: hud.viewData.queryBlock || "Unavailable for geometry queries"
                    delay: 350
                    canvasStyle: true
                }
                Button {
                    id: actionButton
                    objectName: "live_" + slot.modelData.tool
                    anchors.fill: parent
                    enabled: slot.isCorrect ? hud.viewData.selected : hud.viewData.canQuery
                    leftPadding: 9
                    rightPadding: 9
                    scale: enabled && down ? 0.97 : 1.0
                    Behavior on scale { NumberAnimation { duration: 70 } }
                    onClicked: slot.modelData.tool === "remove" ? ui.sandboxEdit("remove", hud.viewData.unitId)
                               : slot.isCorrect ? flow.open("correct") : ui.liveTool(slot.modelData.tool)

                    Accessible.name: slot.modelData.label

                    background: Rectangle {
                        radius: height / 2
                        color: actionButton.hovered ? Theme.canvasGlassHover : Theme.canvasGlass
                        border.width: actionButton.visualFocus ? 2 : 1
                        border.color: actionButton.visualFocus ? Theme.overlaySelection
                                    : slot.isCorrect ? actionButton.tone : Theme.canvasGlassBorder
                        opacity: actionButton.enabled ? 1 : 0.65
                    }

                    readonly property color tone: !slot.isCorrect ? Theme.canvasGlassInk
                                                  : hud.whatIf ? Theme.canvasDanger : Theme.canvasRecovery
                    contentItem: RowLayout {
                        spacing: 4
                        ConsoleIcon {
                            visible: slot.modelData.tool !== "correct"
                            kind: slot.modelData.tool
                            ink: actionButton.tone
                            opacity: actionButton.enabled ? 1 : 0.45
                        }
                        Text {
                            text: slot.modelData.label
                            color: actionButton.tone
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
                            color: Theme.canvasGlassSubtle
                            opacity: actionButton.enabled ? 1 : 0.45
                            Text {
                                id: kbdText
                                objectName: "keycap_" + slot.modelData.key
                                anchors.centerIn: parent
                                text: slot.modelData.key
                                color: Theme.canvasGlassInkSecondary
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
