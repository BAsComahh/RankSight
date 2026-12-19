import MatchTheme 1.0
import QtQuick
import QtQuick.Window

Item {
    id: layer
    property bool interactive: false
    clip: true

    component InkCanvas: Canvas {
        required property bool laser
        readonly property int revision: laser ? telestration.laserRevision : telestration.penRevision
        readonly property var board: telestration.boardRect
        anchors.fill: parent
        antialiasing: true
        onRevisionChanged: requestPaint()
        onBoardChanged: requestPaint()
        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()
        onAvailableChanged: if (available) requestPaint()

        function dot(ctx, x, y, radius, color, alpha) {
            ctx.beginPath()
            ctx.arc(x, y, radius, 0, 2 * Math.PI)
            ctx.fillStyle = color
            ctx.globalAlpha = alpha
            ctx.fill()
        }

        function trace(ctx, thickness, color, alpha) {
            ctx.lineWidth = thickness
            ctx.strokeStyle = color
            ctx.globalAlpha = alpha
            ctx.stroke()
        }

        onPaint: {
            const ctx = getContext("2d")
            ctx.clearRect(0, 0, width, height)
            ctx.lineJoin = "round"
            ctx.lineCap = "round"
            const strokes = laser ? telestration.laserStrokes : telestration.penStrokes
            const left = board.x * width, top = board.y * height
            const w = board.width * width, h = board.height * height
            for (let i = 0; i < strokes.length; ++i) {
                const stroke = strokes[i], points = stroke.points
                let x = left + points[0][0] * w, y = top + points[0][1] * h
                const ink = Theme.inkColor(stroke.colorKey)
                if (points.length === 1) {
                    dot(ctx, x, y, 3.5, Theme.telestrationOutline, 1)
                    dot(ctx, x, y, 2.5, ink, 1)
                } else {
                    ctx.beginPath()
                    ctx.moveTo(x, y)
                    for (let j = 1; j < points.length; ++j) {
                        const nextX = left + points[j][0] * w, nextY = top + points[j][1] * h
                        ctx.quadraticCurveTo(x, y, (x + nextX) / 2, (y + nextY) / 2)
                        x = nextX
                        y = nextY
                    }
                    ctx.lineTo(x, y)
                    trace(ctx, 6, Theme.telestrationOutline, 1)
                    trace(ctx, 3.5, ink, 1)
                }
            }
        }
    }

    InkCanvas { objectName: "penCanvas"; laser: false }
    InkCanvas {
        objectName: "laserCanvas"
        laser: true
        opacity: telestration.laserOpacity
    }

    function cancelDraft() {
        if (input.item) input.item.cancelDraft()
    }
    onVisibleChanged: if (!visible) cancelDraft()
    onEnabledChanged: if (!enabled) cancelDraft()
    onXChanged: cancelDraft()
    onYChanged: cancelDraft()
    onWidthChanged: cancelDraft()
    onHeightChanged: cancelDraft()
    Window.onActiveChanged: if (!Window.active) cancelDraft()

    Loader {
        id: input
        anchors.fill: parent
        active: layer.interactive
        sourceComponent: MouseArea {
            objectName: "telestrationInput"
            enabled: telestration.allowed && telestration.drawing && width > 1 && height > 1
            acceptedButtons: Qt.LeftButton | Qt.RightButton
            cursorShape: Qt.CrossCursor
            preventStealing: true
            property int token: 0
            function cancelDraft() {
                if (token) telestration.cancelStroke(token)
                token = 0
            }
            onEnabledChanged: if (!enabled) cancelDraft()
            onPressed: mouse => {
                if (mouse.button === Qt.RightButton) telestration.exitDrawing()
                else token = telestration.beginStroke(mouse.x / width, mouse.y / height)
            }
            onPositionChanged: mouse => {
                if (token && (mouse.buttons & Qt.LeftButton))
                    telestration.appendPoint(mouse.x / width, mouse.y / height, token)
            }
            onReleased: mouse => {
                if (token && mouse.button === Qt.LeftButton) {
                    telestration.appendPoint(mouse.x / width, mouse.y / height, token)
                    telestration.endStroke(token)
                    token = 0
                }
            }
            onCanceled: cancelDraft()
        }
    }
}
