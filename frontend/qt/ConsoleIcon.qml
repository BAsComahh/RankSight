import QtQuick

Canvas {
    required property string kind
    required property color ink
    implicitWidth: 14
    implicitHeight: 14
    antialiasing: true
    onKindChanged: requestPaint()
    onInkChanged: requestPaint()
    onPaint: {
        const ctx = getContext("2d")
        ctx.clearRect(0, 0, width, height)
        ctx.strokeStyle = String(ink)
        ctx.fillStyle = String(ink)
        ctx.lineWidth = 1.5
        ctx.lineCap = "round"
        ctx.lineJoin = "round"
        function line(...points) {
            ctx.beginPath()
            ctx.moveTo(points[0], points[1])
            for (let i = 2; i < points.length; i += 2)
                ctx.lineTo(points[i], points[i+1])
            ctx.stroke()
        }
        if (kind === "sidebar" || kind === "toolbar") {
            ctx.strokeRect(1, 1.5, 12, 11)
            if (kind === "sidebar") line(9, 2, 9, 12)
            else line(1, 5, 13, 5)
        } else if (kind === "audience") {
            ctx.strokeRect(1, 1.5, 12, 8)
            line(7, 9.5, 7, 12.5)
            line(4, 12.5, 10, 12.5)
        } else if (kind === "recovery") {
            line(1.5, 5, 1.5, 1.5, 5, 1.5)
            line(9, 1.5, 12.5, 1.5, 12.5, 5)
            line(1.5, 9, 1.5, 12.5, 5, 12.5)
            line(9, 12.5, 12.5, 12.5, 12.5, 9)
            line(4.5, 7, 9.5, 7)
            line(7, 4.5, 7, 9.5)
        } else if (kind === "sun") {
            ctx.beginPath()
            ctx.arc(7, 7, 2.7, 0, Math.PI * 2)
            ctx.stroke()
            for (let i = 0; i < 8; i++) {
                const a = i * Math.PI / 4
                ctx.beginPath()
                ctx.moveTo(7 + Math.cos(a) * 4.5, 7 + Math.sin(a) * 4.5)
                ctx.lineTo(7 + Math.cos(a) * 6.0, 7 + Math.sin(a) * 6.0)
                ctx.stroke()
            }
        } else if (kind === "moon") {
            ctx.beginPath()
            ctx.moveTo(6, 1.5)
            ctx.bezierCurveTo(-1, 3, 0.5, 12.5, 7, 12.5)
            ctx.quadraticCurveTo(11.5, 12.5, 12.5, 8)
            ctx.quadraticCurveTo(5.5, 8.5, 6, 1.5)
            ctx.stroke()
        } else if (kind === "select") {
            line(2, 1.5, 12, 6, 7.5, 7.5, 6, 12, 2, 1.5)
            line(8, 8, 12, 12)
        } else if (kind === "laser") {
            line(1.5, 10, 6, 5.5, 8.5, 8, 4, 12.5, 1.5, 10)
            line(7.5, 6.5, 10, 4)
            line(8.5, 1.5, 9, 2)
            line(12, 5, 12.5, 5.5)
            ctx.beginPath()
            ctx.arc(11.5, 2.5, 1.4, 0, 2 * Math.PI)
            ctx.fill()
        } else if (kind === "pen") {
            line(1.5, 12.5, 2.5, 8.5, 9.5, 1.5, 12.5, 4.5, 5.5, 11.5, 1.5, 12.5)
            line(7.5, 3.5, 10.5, 6.5)
            line(2.5, 8.5, 5.5, 11.5)
        } else if (kind === "distance") {
            line(1.5, 4, 1.5, 10)
            line(12.5, 4, 12.5, 10)
            line(1.5, 7, 12.5, 7)
            line(5, 5, 5, 7)
            line(9, 5, 9, 7)
        } else if (kind === "los") {
            ctx.beginPath()
            ctx.moveTo(1, 7)
            ctx.bezierCurveTo(4, 1, 10, 1, 13, 7)
            ctx.bezierCurveTo(10, 13, 4, 13, 1, 7)
            ctx.stroke()
            ctx.beginPath()
            ctx.arc(7, 7, 1.6, 0, Math.PI * 2)
            ctx.fill()
        } else if (kind === "move") {
            line(1, 7, 13, 7)
            line(7, 1, 7, 13)
            line(5, 3, 7, 1, 9, 3)
            line(5, 11, 7, 13, 9, 11)
            line(3, 5, 1, 7, 3, 9)
            line(11, 5, 13, 7, 11, 9)
        } else if (kind === "undo") {
            line(5, 2, 1.5, 5.5, 5, 9)
            ctx.beginPath()
            ctx.moveTo(2, 5.5)
            ctx.lineTo(7.5, 5.5)
            ctx.quadraticCurveTo(12.5, 5.5, 12.5, 11.5)
            ctx.stroke()
        } else if (kind === "reset") {
            ctx.beginPath()
            ctx.arc(7.3, 7, 5, -2.7, 2.7)
            ctx.stroke()
            line(2, 1.5, 2, 5.5, 6, 5.5)
        } else if (kind === "layers") {
            line(1, 4.5, 7, 1.5, 13, 4.5, 7, 7.5, 1, 4.5)
            line(1.5, 7.5, 7, 10.2, 12.5, 7.5)
            line(1.5, 10.5, 7, 13, 12.5, 10.5)
        } else if (kind === "masks") {
            ctx.beginPath()
            ctx.moveTo(2, 5)
            ctx.bezierCurveTo(3, 0, 12, 0, 12.5, 6)
            ctx.bezierCurveTo(13, 11, 9, 9, 7, 12)
            ctx.bezierCurveTo(4, 14, 0, 11, 2, 5)
            ctx.stroke()
            line(4, 8, 8, 4)
            line(6, 9.5, 10, 5.5)
        } else if (kind === "trays") {
            ctx.strokeRect(1.5, 2.5, 11, 9)
            line(4, 9, 10, 9)
        } else if (kind === "labels") {
            line(1.5, 1.5, 7, 1.5, 13, 7.5, 7.5, 13, 1.5, 7, 1.5, 1.5)
            ctx.beginPath()
            ctx.arc(4.5, 4.5, 1, 0, Math.PI * 2)
            ctx.fill()
        } else if (kind === "terrain") {
            line(1, 11.5, 5.5, 2.5, 10, 11.5, 1, 11.5)
            line(8, 7.5, 10, 5, 13, 11.5, 10, 11.5)
        } else if (kind === "remove") {
            line(2, 3.5, 12, 3.5)
            line(5, 3, 5, 1.5, 9, 1.5, 9, 3)
            line(3, 4, 4, 12.5, 10, 12.5, 11, 4)
            line(7, 6, 7, 10)
        } else if (kind === "more") {
            for (let i = 0; i < 3; i++) {
                ctx.beginPath()
                ctx.arc(3 + i * 4, 7, 1.35, 0, Math.PI * 2)
                ctx.fill()
            }
        } else if (kind === "close") {
            ctx.beginPath()
            ctx.moveTo(3.5, 3.5); ctx.lineTo(10.5, 10.5)
            ctx.moveTo(10.5, 3.5); ctx.lineTo(3.5, 10.5)
            ctx.stroke()
        }
    }
}
